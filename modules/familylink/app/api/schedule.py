"""A child's Family Link weekly schedule, for Admin: the daily limit for each weekday
(editable) and the bedtime hours (shown only; still changed in Family Link).

The last schedule synced is stored (ScheduleSnapshot), so Admin still shows it -- with
its date -- when Google can't be reached, e.g. an expired cookie. A write only counts
once a re-read shows it: Google answers 200 even for a write that did nothing.
"""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_reader
from app.core.config import settings
from app.db.session import get_db
from app.models import ScheduleSnapshot
from app.services.familylink_client import FamilyLinkAuthError, FamilyLinkClient, FamilyLinkError
from app.services.play_hours import play_hours

router = APIRouter(prefix="/people/{child}", tags=["schedule"])

# Google applies a write a moment later; HAFamilyLink re-reads after 3 s and then 5 s.
READ_BACK_DELAYS = (0.0, 3.0, 5.0)


class Window(BaseModel):
    from_: str = Field(alias="from")  # "HH:MM"
    to: str


class DayIn(BaseModel):
    day: str  # monday ... sunday
    minutes: int | None = None  # None: leave the daily limit as it is
    bedtime: Window | None = None  # None: leave the bedtime as it is


class ScheduleIn(BaseModel):
    limits_on: bool
    days: list[DayIn]  # only the days to change are needed


def _person(child: str) -> str:
    cfg = settings.child(child)
    if cfg is None:
        raise HTTPException(
            status_code=422, detail=f"Kiosk child {child!r} is not linked to a Family Link account (Admin)",
            headers={"X-Error-Code": "not_linked"},
        )
    return cfg.person_id


def _save(db: Session, child: str, schedule: dict) -> datetime:
    now = datetime.now(UTC).replace(tzinfo=None)
    row = db.get(ScheduleSnapshot, child) or ScheduleSnapshot(child_id=child)
    row.data, row.synced_at = json.dumps(schedule), now
    db.add(row)
    db.commit()
    return now


def _out(child: str, schedule: dict, synced_at: datetime, source: str, exc: FamilyLinkError | None = None) -> dict:
    return {
        "child": child, "source": source, "error": _error_text(exc) if exc else None,
        # The same as a code, which Admin writes in the household's language (ADR-0051).
        "error_code": None if exc is None
        else "sign_in_expired" if isinstance(exc, FamilyLinkAuthError) else "unreachable",
        "synced_at": synced_at.replace(tzinfo=UTC).isoformat(), **schedule,
    }


def _bad_gateway(exc: FamilyLinkError) -> HTTPException:
    signed_out = {"X-Error-Code": "signed_out"} if isinstance(exc, FamilyLinkAuthError) else None
    return HTTPException(status_code=502, detail=_error_text(exc), headers=signed_out)


def _error_text(exc: FamilyLinkError) -> str:
    if isinstance(exc, FamilyLinkAuthError):
        return "Connexion Family Link expirée : renouvelle le cookie."
    return f"Family Link ne répond pas : {exc}"


@router.get("/schedule")
def get_schedule(
    child: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilyLinkClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """Live when Google answers (and stored); otherwise the last stored one, marked
    source="cache" with the reason. 502 only when there's nothing stored yet."""
    person = _person(child)
    try:
        schedule = client.get_time_limits(person)
    except FamilyLinkError as exc:
        row = db.get(ScheduleSnapshot, child)
        if row is None:
            raise _bad_gateway(exc) from exc
        return _out(child, json.loads(row.data), row.synced_at, "cache", exc)
    return _out(child, schedule, _save(db, child, schedule), "live")


def _todays_play_hours(db: Session, client: FamilyLinkClient, child: str, person: str) -> dict | None:
    """Today's hours outside bedtime and school time, from the weekly schedule (live, else
    the last one stored). None when there's no schedule at all."""
    try:
        schedule = client.get_time_limits(person)
        _save(db, child, schedule)
    except FamilyLinkError:
        row = db.get(ScheduleSnapshot, child)
        if row is None:
            return None
        schedule = json.loads(row.data)
    weekday = datetime.now(ZoneInfo(settings.familylink_timezone)).weekday()
    return play_hours(schedule, weekday)


@router.get("/linked")
def get_linked(child: str) -> dict[str, bool]:
    """Whether this child has an account here. Asks nobody outside, so the kiosk can show its 🎮 at once."""
    return {"linked": settings.child(child) is not None}


@router.get("/today")
def get_today(
    child: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilyLinkClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """What the kiosk's 🎮 card shows: today's limit, minutes used and left (exact, from
    Google), whether the device is locked now, tonight's bedtime — and `hours`, when the
    child can use the device today (outside bedtime and school time, like Steam's playtime
    hours). Read-only."""
    person = _person(child)
    try:
        today = client.get_today(person)
    except FamilyLinkError as exc:
        raise _bad_gateway(exc) from exc
    return {"child": child, **today, "hours": _todays_play_hours(db, client, child, person)}


@router.put("/schedule")
def put_schedule(
    child: str,
    payload: ScheduleIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilyLinkClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    person = _person(child)
    for d in payload.days:
        if d.minutes is not None and not 0 <= d.minutes <= 1440:
            raise HTTPException(status_code=422, detail="minutes must be between 0 and 1440")
        if d.bedtime is not None:
            for t in (d.bedtime.from_, d.bedtime.to):
                if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
                    raise HTTPException(status_code=422, detail=f"Not a time: {t!r} (HH:MM)")
    try:
        current = client.get_time_limits(person)
        by_day = {d["day"]: d for d in current["days"]}
        wanted, wanted_bed = {}, {}
        for d in payload.days:
            day = by_day.get(d.day.lower())
            if day is None:
                raise HTTPException(status_code=422, detail=f"Unknown day {d.day!r} in this account's schedule")
            if d.minutes is not None and day["minutes"] != d.minutes:
                if not day.get("slot"):
                    raise HTTPException(status_code=422, detail=f"No daily-limit id for {d.day!r} in this account")
                wanted[day["day"]] = d.minutes
                client.set_daily_limit(person, day["slot"], d.minutes, payload.limits_on)
            bed = day.get("bedtime") or {}
            if d.bedtime is not None and (bed.get("from"), bed.get("to")) != (d.bedtime.from_, d.bedtime.to):
                if not bed.get("slot"):
                    raise HTTPException(status_code=422, detail=f"No bedtime id for {d.day!r} in this account")
                wanted_bed[day["day"]] = (d.bedtime.from_, d.bedtime.to)
                client.set_bedtime(person, bed["slot"], d.bedtime.from_, d.bedtime.to)
        if current["limits_on"] != payload.limits_on:
            client.set_daily_limits_enabled(person, payload.limits_on)

        after = current
        for delay in READ_BACK_DELAYS:
            time.sleep(delay)
            after = client.get_time_limits(person)
            got = {d["day"]: d["minutes"] for d in after["days"]}
            got_bed = {d["day"]: ((d.get("bedtime") or {}).get("from"), (d.get("bedtime") or {}).get("to")) for d in after["days"]}
            if (after["limits_on"] == payload.limits_on and all(got.get(k) == v for k, v in wanted.items())
                    and all(got_bed.get(k) == v for k, v in wanted_bed.items())):
                break
        else:
            raise HTTPException(
                status_code=502,
                detail="Google a accepté la modification mais ne l'affiche pas : rien n'a changé dans Family Link.",
                headers={"X-Error-Code": "not_shown"},
            )
    except FamilyLinkError as exc:
        raise _bad_gateway(exc) from exc
    return _out(child, after, _save(db, child, after), "live")
