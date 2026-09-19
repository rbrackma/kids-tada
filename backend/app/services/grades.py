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
    db: Session, scale_max: float, coin_threshold_min: float, coin_threshold_max: float
) -> GradeSettings:
    if scale_max <= 0:
        raise InvalidGradeSettingsError("scale_max must be positive")
    if not (0 <= coin_threshold_min <= coin_threshold_max <= scale_max):
        raise InvalidGradeSettingsError(
            "thresholds must satisfy 0 <= min <= max <= scale_max"
        )

    row = get_grade_settings(db)
    row.scale_max = scale_max
    row.coin_threshold_min = coin_threshold_min
    row.coin_threshold_max = coin_threshold_max
    db.commit()
    db.refresh(row)
    return row


def _normalize(grade_value: float, out_of: float, scale_max: float) -> float:
    """A 9/10 test compares correctly against a 0-20 threshold."""
    if out_of <= 0:
        return 0.0
    return grade_value / out_of * scale_max


def list_grades(db: Session, child_id: str) -> list[GradeItem]:
    """Every grade this child has that clears the admin's threshold and has
    not already been acknowledged. This is the whole display policy: no
    date window, no "ahead" concept — a grade is either good enough to show
    right now, or it is not shown at all."""
    raws = _get("/grades", {"child_id": child_id})
    grade_settings = get_grade_settings(db)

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
        normalized = _normalize(raw["grade_value"], raw["out_of"], grade_settings.scale_max)
        if not (grade_settings.coin_threshold_min <= normalized <= grade_settings.coin_threshold_max):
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
