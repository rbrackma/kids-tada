"""A child's Family Link weekly schedule, for Admin: the daily limit for each weekday
(editable) and the bedtime hours (shown only; still changed in Family Link).

The last schedule synced is stored (ScheduleSnapshot), so Admin still shows it -- with
its date -- when Google can't be reached, e.g. an expired cookie. A write only counts
once a re-read shows it: Google answers 200 even for a write that did nothing.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client
from app.core.config import settings
from app.db.session import get_db
from app.models import ScheduleSnapshot
from app.services.familylink_client import FamilyLinkAuthError, FamilyLinkClient, FamilyLinkError

router = APIRouter(prefix="/people/{child}", tags=["schedule"])

# Google applies a write a moment later; HAFamilyLink re-reads after 3 s and then 5 s.
READ_BACK_DELAYS = (0.0, 3.0, 5.0)


class DayIn(BaseModel):
    day: str  # monday ... sunday
    minutes: int


class ScheduleIn(BaseModel):
    limits_on: bool
    days: list[DayIn]  # only the days to change are needed


def _person(child: str) -> str:
    cfg = settings.child(child)
    if cfg is None:
        raise HTTPException(status_code=422, detail=f"No FAMILYLINK_CHILD_N_* block configured for kiosk child {child!r}")
    return cfg.person_id


def _save(db: Session, child: str, schedule: dict) -> datetime:
    now = datetime.now(UTC).replace(tzinfo=None)
    row = db.get(ScheduleSnapshot, child) or ScheduleSnapshot(child_id=child)
    row.data, row.synced_at = json.dumps(schedule), now
    db.add(row)
    db.commit()
    return now


def _out(child: str, schedule: dict, synced_at: datetime, source: str, error: str | None = None) -> dict:
    return {
        "child": child, "source": source, "error": error,
        "synced_at": synced_at.replace(tzinfo=UTC).isoformat(), **schedule,
    }


def _error_text(exc: FamilyLinkError) -> str:
    if isinstance(exc, FamilyLinkAuthError):
        return "Connexion Family Link expirée : renouvelle le cookie."
    return f"Family Link ne répond pas : {exc}"


@router.get("/schedule")
def get_schedule(
    child: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilyLinkClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """Live when Google answers (and stored); otherwise the last stored one, marked
    source="cache" with the reason. 502 only when there's nothing stored yet."""
    person = _person(child)
    try:
        schedule = client.get_time_limits(person)
    except FamilyLinkError as exc:
        row = db.get(ScheduleSnapshot, child)
        if row is None:
            raise HTTPException(status_code=502, detail=_error_text(exc)) from exc
        return _out(child, json.loads(row.data), row.synced_at, "cache", _error_text(exc))
    return _out(child, schedule, _save(db, child, schedule), "live")


@router.get("/today")
def get_today(
    child: str,
    client: FamilyLinkClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """What the kiosk's 🎮 card shows: today's limit, minutes used and left (exact, from
    Google), whether the device is locked now, tonight's bedtime. Read-only."""
    person = _person(child)
    try:
        return {"child": child, **client.get_today(person)}
    except FamilyLinkError as exc:
        raise HTTPException(status_code=502, detail=_error_text(exc)) from exc


@router.put("/schedule")
def put_schedule(
    child: str,
    payload: ScheduleIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilyLinkClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    person = _person(child)
    for d in payload.days:
        if not 0 <= d.minutes <= 1440:
            raise HTTPException(status_code=422, detail="minutes must be between 0 and 1440")
    try:
        current = client.get_time_limits(person)
        by_day = {d["day"]: d for d in current["days"]}
        wanted = {}
        for d in payload.days:
            day = by_day.get(d.day.lower())
            if day is None or not day.get("slot"):
                raise HTTPException(status_code=422, detail=f"Unknown day {d.day!r} in this account's schedule")
            if day["minutes"] != d.minutes:
                wanted[day["day"]] = d.minutes
                client.set_daily_limit(person, day["slot"], d.minutes, payload.limits_on)
        if current["limits_on"] != payload.limits_on:
            client.set_daily_limits_enabled(person, payload.limits_on)

        after = current
        for delay in READ_BACK_DELAYS:
            time.sleep(delay)
            after = client.get_time_limits(person)
            got = {d["day"]: d["minutes"] for d in after["days"]}
            if after["limits_on"] == payload.limits_on and all(got.get(k) == v for k, v in wanted.items()):
                break
        else:
            raise HTTPException(
                status_code=502,
                detail="Google a accepté la modification mais ne l'affiche pas : rien n'a changé dans Family Link.",
            )
    except FamilyLinkError as exc:
        raise HTTPException(status_code=502, detail=_error_text(exc)) from exc
    return _out(child, after, _save(db, child, after), "live")
