"""Timetable on the kiosk: today and the next school day, above homework (ADR-0026).

The backend talks to the same homework provider module (ADR-0022) and reuses
its client conventions, but a lesson has no local state to protect — the
school's timetable is the whole truth, end to end — so unlike
`services/homework.py` this file only ever reads, and awards no coins.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")

# The provider does its own upstream I/O, but the kiosk is a touchscreen a
# child is standing in front of — better a fast "not available" than a spinner.
_TIMEOUT_SECONDS = 8.0

# How far ahead to search for "the next school day that actually has a
# lesson" — bounded so a long holiday returns nothing rather than scanning
# forever (ADR-0026).
_LOOKAHEAD_DAYS = 21


class ProviderUnavailableError(Exception):
    """The homework/timetable module could not be reached, or answered badly."""


@dataclass
class LessonItem:
    id: str
    subject: str
    color: str
    start: str
    end: str
    room: str
    teacher: str
    canceled: bool


@dataclass
class TimetableView:
    today: list[LessonItem]
    next_school_day: list[LessonItem]
    next_school_day_date: date | None


def provider_enabled() -> bool:
    return bool(settings.homework_provider_url)


def _today_local() -> date:
    """Today in the household's timezone — see services/tasks.py::_today_local
    for why `date.today()` is wrong in a container."""
    return datetime.now(ZoneInfo(settings.timezone)).date()


def _get(path: str, params: dict | None = None):
    url = f"{settings.homework_provider_url.rstrip('/')}{path}"
    try:
        response = httpx.get(url, params=params or {}, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailableError(str(exc)) from exc


def provider_supports_timetable() -> bool:
    """Whether the configured module actually advertises the capability.

    Mirrors homework's per-child coverage check: a module that never
    implemented `GET /timetable` is a valid, honest implementation, and the
    kiosk simply shows no timetable strip rather than erroring (ADR-0026).
    """
    data = _get("/provider")
    return "read_timetable" in data.get("capabilities", [])


def provider_covers_child(child_id: str) -> bool:
    data = _get("/provider")
    return any(c.get("id") == child_id for c in data.get("children", []))


def _to_item(raw: dict) -> LessonItem:
    return LessonItem(
        id=raw["id"],
        subject=raw["subject"],
        color=raw["color"],
        start=raw["start"],
        end=raw["end"],
        room=raw["room"],
        teacher=raw["teacher"],
        canceled=raw["canceled"],
    )


def get_timetable(child_id: str) -> TimetableView:
    """Today's lessons, plus the next school day's — no calendar needed.

    "Next school day" is the first date after today that the fetched window
    actually has a lesson on — ADR-0026's version of ADR-0023's base-cutoff
    trick for homework. Not literally tomorrow (an empty Saturday on a
    Friday) and not a fixed weekday-skip (a public holiday has no lessons
    either), so neither a school calendar nor a holiday table is needed.
    """
    today = _today_local()
    raws = _get(
        "/timetable",
        {
            "child_id": child_id,
            "date_from": today.isoformat(),
            "date_to": (today + timedelta(days=_LOOKAHEAD_DAYS)).isoformat(),
        },
    )

    by_day: dict[date, list[dict]] = {}
    for raw in raws:
        by_day.setdefault(date.fromisoformat(raw["day"]), []).append(raw)

    def _sorted(day_raws: list[dict]) -> list[LessonItem]:
        return [_to_item(r) for r in sorted(day_raws, key=lambda r: r["start"])]

    next_day = next((d for d in sorted(by_day) if d > today), None)

    return TimetableView(
        today=_sorted(by_day.get(today, [])),
        next_school_day=_sorted(by_day[next_day]) if next_day is not None else [],
        next_school_day_date=next_day,
    )
