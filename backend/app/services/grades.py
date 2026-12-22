"""Grades on the kiosk: what counts as "good enough to show" (ADR-0028).

The backend talks to the same provider module homework and the timetable use
(ADR-0022) and never to Pronote directly. A grade is fully read-only upstream
— there is no checkbox to write back — so unlike homework this file never
pushes anything; it only decides which of the module's grades clear the
admin's threshold, and records a child's tap as a coin award.

Display policy, in one place: the admin's threshold range is *both* the
display filter and the coin-eligible range — a grade outside it is not shown
at all, not shown-without-a-coin. Once acknowledged, a grade never reappears,
which is what lets the kiosk's whole grades strip vanish again once nothing
new remains.
"""

import logging
import re
from dataclasses import dataclass
from datetime import date

import httpx
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinTransaction, GradeAcknowledgement, GradeSettings
from app.services.coins import get_balance, get_todays_earned

logger = logging.getLogger("uvicorn.error")

# Same reasoning as services/timetable.py: the module does its own upstream
# I/O, but the kiosk is a touchscreen a child is standing in front of.
_TIMEOUT_SECONDS = 8.0

_SETTINGS_ID = "global"


class ProviderUnavailableError(Exception):
    """The provider module could not be reached, or answered badly."""


class GradeNotEligibleError(Exception):
    """This grade is not currently in the admin's coin-eligible range, is
    already acknowledged, or does not belong to this child."""


class InvalidGradeSettingsError(Exception):
    """The requested scale/threshold values are not a sane range."""


@dataclass
class GradeItem:
    id: str
    subject: str
    color: str
    grade_value: float
    out_of: float
    date: date
    coin_value: int
    # How to write the grade when "value/out of" would mean nothing to the family: "2-" where
    # 1 is the best grade. None: show value/out of, as before.
    grade_text: str | None = None


def provider_enabled() -> bool:
    return bool(settings.homework_provider_url)


def _get(path: str, params: dict | None = None):
    url = f"{settings.homework_provider_url.rstrip('/')}{path}"
    try:
        response = httpx.get(url, params=params or {}, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailableError(str(exc)) from exc


def provider_covers_child(child_id: str) -> bool:
    data = _get("/provider")
    return any(c.get("id") == child_id for c in data.get("children", []))


def provider_supports_grades() -> bool:
    """Whether the configured module actually advertises the capability — a
    module that never implemented `GET /grades` is a valid implementation
    (ADR-0028), same as homework's `read_timetable` check."""
    data = _get("/provider")
    return "read_grades" in data.get("capabilities", [])


def get_grade_settings(db: Session) -> GradeSettings:
    row = db.get(GradeSettings, _SETTINGS_ID)
    if row is None:
        row = GradeSettings(id=_SETTINGS_ID)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def update_grade_settings(
    db: Session, scale_max: float, coin_threshold_min: float, coin_threshold_max: float,
    scale_worst: float | None = None,
) -> GradeSettings:
    """`scale_worst` None keeps the one in place (an Admin page opened before ADR-0067)."""
    row = get_grade_settings(db)
    worst = worst_grade(row) if scale_worst is None else scale_worst
    if worst < 0 or scale_max < 0 or worst == scale_max:
        raise InvalidGradeSettingsError("the worst and the best grade must be two different positive numbers")
    low, high = sorted((worst, scale_max))
    if not (low <= coin_threshold_min <= coin_threshold_max <= high):
        raise InvalidGradeSettingsError("thresholds must satisfy min <= max, both on the scale")

    row.scale_worst = worst
    row.scale_max = scale_max
    row.coin_threshold_min = coin_threshold_min
    row.coin_threshold_max = coin_threshold_max
    db.commit()
    db.refresh(row)
    return row


def worst_grade(row: GradeSettings) -> float:
    return row.scale_worst if row.scale_worst is not None else 0.0


# School modules report "value out of", higher is better. Schulmanager's German grades arrive as
# points out of 15 (ADR-0055), with the official table: 1 = 14, 2 = 11 ... 5 = 2, 6 = 0. That table
# isn't a straight line from 6 to 1, so on the German scale it is read backwards, not scaled.
_GERMAN_POINTS = 15.0
_GERMAN_SCALE = (6.0, 1.0)
_WRITTEN_NOTE_RE = re.compile(r"^\s*([1-6](?:[.,]\d+)?\s*[+-]?)\s*(?:·|$)")


def _normalize(grade_value: float, out_of: float, worst: float, best: float) -> float:
    """The grade on the household's own scale: a 9/10 test is an 18 from 0 to 20, and 11
    German points are a 2 from 6 to 1."""
    if out_of <= 0:
        return worst
    if out_of == _GERMAN_POINTS and (worst, best) == _GERMAN_SCALE:
        if grade_value <= 0:
            return worst
        return min(worst, max(best, (17 - grade_value) / 3))
    return worst + grade_value / out_of * (best - worst)


def _grade_text(raw: dict, normalized: float, worst: float, best: float) -> str | None:
    """Only where a smaller number is better: "11/15" says nothing to a family that counts from
    1 to 6. The grade as the school wrote it when the module passes it on, else the converted one."""
    if best > worst:
        return None
    written = _WRITTEN_NOTE_RE.match(raw.get("comment") or "")
    return written.group(1).strip() if written else f"{round(normalized, 1):g}"


def list_grades(db: Session, child_id: str) -> list[GradeItem]:
    """Every grade this child has that clears the admin's threshold and has
    not already been acknowledged. This is the whole display policy: no
    date window, no "ahead" concept — a grade is either good enough to show
    right now, or it is not shown at all."""
    raws = _get("/grades", {"child_id": child_id})
    grade_settings = get_grade_settings(db)
    worst, best = worst_grade(grade_settings), grade_settings.scale_max

    acknowledged_ids = {
        row.id
        for row in db.query(GradeAcknowledgement.id).filter(
            GradeAcknowledgement.child_id == child_id
        )
    }

    items = []
    for raw in raws:
        if raw["id"] in acknowledged_ids:
            continue
        normalized = _normalize(raw["grade_value"], raw["out_of"], worst, best)
        # The tolerance is for thirds (a 2+ is 1.666...), not for a more generous range.
        if not (grade_settings.coin_threshold_min - 1e-9 <= normalized <= grade_settings.coin_threshold_max + 1e-9):
            continue
        items.append(
            GradeItem(
                id=raw["id"],
                subject=raw["subject"],
                color=raw["color"],
                grade_value=raw["grade_value"],
                out_of=raw["out_of"],
                date=date.fromisoformat(raw["date"]),
                coin_value=settings.grade_coin_value,
                grade_text=_grade_text(raw, normalized, worst, best),
            )
        )
    items.sort(key=lambda i: i.date, reverse=True)
    return items


def acknowledge_grade(db: Session, child_id: str, grade_id: str) -> tuple[int, int, int, int]:
    """A child taps a good grade: award the coin, and make sure it never
    shows again. Re-derives the grade from the *current* eligible list rather
    than trusting the id alone, so a grade that has fallen out of range (the
    admin just tightened the slider) or already been acknowledged cannot be
    tapped for a second coin.

    Returns (coins_awarded, balance, coins_gained_today, coins_lost_today).
    """
    items = list_grades(db, child_id)
    item = next((i for i in items if i.id == grade_id), None)
    if item is None:
        raise GradeNotEligibleError(grade_id)

    db.add(
        GradeAcknowledgement(
            id=item.id,
            child_id=child_id,
            subject=item.subject,
            grade_value=item.grade_value,
            out_of=item.out_of,
            coins_awarded=item.coin_value,
        )
    )
    db.add(
        CoinTransaction(
            child_id=child_id,
            task_occurrence_id=None,
            amount=item.coin_value,
            reason="grade_acknowledgement",
        )
    )
    try:
        db.commit()
    except IntegrityError:
        # A concurrent double-tap got there first.
        db.rollback()
        raise GradeNotEligibleError(grade_id) from None

    return item.coin_value, get_balance(db, child_id), *get_todays_earned(db, child_id)
