"""Kiosk-facing timetable endpoint (ADR-0026).

Read-only: unlike homework there is nothing here for the kiosk to write back,
so this is a single GET and nothing else. Sits in front of the same provider
module as homework (ADR-0022) so the kiosk browser never needs to know the
module's URL.
"""

from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.config import settings
from app.services.timetable import (
    ProviderUnavailableError,
    get_timetable,
    provider_covers_child,
    provider_enabled,
    provider_supports_timetable,
)

router = APIRouter(tags=["timetable"])


class LessonOut(BaseModel):
    id: str
    subject: str
    color: str
    start: str
    end: str
    room: str
    teacher: str
    canceled: bool


class TimetableOut(BaseModel):
    # False when no provider is configured at all, or the child has no
    # account with it — the kiosk hides the whole strip rather than an
    # empty one (mirrors homework's ADR-0023 degrading policy).
    enabled: bool
    # False when a provider is configured but unreachable; the kiosk keeps
    # its cached copy with a staleness badge instead of a hard error.
    available: bool
    today: list[LessonOut]
    next_school_day: list[LessonOut]
    next_school_day_date: date | None


def _unknown_child(child_id: str) -> bool:
    return all(c.id != child_id for c in settings.children)


def _empty(*, enabled: bool, available: bool) -> TimetableOut:
    return TimetableOut(
        enabled=enabled,
        available=available,
        today=[],
        next_school_day=[],
        next_school_day_date=None,
    )


@router.get("/children/{child_id}/timetable", response_model=TimetableOut)
def list_timetable(child_id: str) -> TimetableOut:
    if _unknown_child(child_id):
        raise HTTPException(status_code=404, detail="Unknown child")

    if not provider_enabled():
        return _empty(enabled=False, available=False)

    try:
        # A module that covers this child but never implemented the
        # capability is a valid implementation (ADR-0026) — same result as
        # not covering the child at all: no strip, not an empty one.
        if not provider_covers_child(child_id) or not provider_supports_timetable():
            return _empty(enabled=False, available=False)
        view = get_timetable(child_id)
    except ProviderUnavailableError:
        # Deliberately not a 5xx: the kiosk polls this every minute and an
        # unreachable module is an expected, recoverable state.
        return _empty(enabled=True, available=False)

    return TimetableOut(
        enabled=True,
        available=True,
        today=[LessonOut(**vars(i)) for i in view.today],
        next_school_day=[LessonOut(**vars(i)) for i in view.next_school_day],
        next_school_day_date=view.next_school_day_date,
    )
