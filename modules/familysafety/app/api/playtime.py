"""A child's Windows limits, for Admin and the kiosk's 🎮 card (ADR-0066).

Same shapes as the Steam module's, so both screens treat them alike: limits on or
off, allowed hours and minutes per day, today's extra time. Every write is read back;
if Microsoft doesn't show it, the call fails (502) and nothing is reported as saved.

A day raised by a reward shows its *normal* limit in the week, and the raised one
under `today`: saving the week again must not make the extra minutes permanent.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import partial

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_reader
from app.core.config import settings
from app.db.session import get_db
from app.services import grants
from app.services.apps import parse_apps, parse_usage
from app.services.familysafety_client import (
    DAY_MINUTES,
    FamilySafetyAuthError,
    FamilySafetyClient,
    FamilySafetyError,
    FamilySafetyNotShown,
    FamilySafetyRefused,
    Override,
)
from app.services.pause import pause

USAGE_DAYS_BACK = 6

router = APIRouter(prefix="/people/{child}", tags=["playtime"])


class DayOut(BaseModel):
    day: int  # 0 = Sunday ... 6 = Saturday
    minutes: int | None  # None = no time limit
    hours: dict


class TodayOut(BaseModel):
    day: int
    minutes: int | None  # what applies right now; None = no limit
    playable: bool  # False when no allowed hours are left today
    locked: bool  # locked by a parent
    extra: dict | None  # {minutes, until}


class ScheduleOut(BaseModel):
    child: str
    limits_on: bool
    days: list[DayOut]
    today: TodayOut


class DayIn(BaseModel):
    minutes: int | None
    # {"mode": "all" | "none" | "range", "from": "HH:MM", "to": "HH:MM"}, or
    # {"mode": "keep"} to leave a day's hours exactly as Microsoft has them.
    hours: dict


class ScheduleIn(BaseModel):
    limits_on: bool
    days: list[DayIn]  # 7, Sunday first


class TodayIn(BaseModel):
    minutes: int | None  # today's total; None removes today's extra time


def _clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def hours_out(hours: tuple[tuple[int, int], ...]) -> dict:
    merged: list[tuple[int, int]] = []
    for start, end in hours:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    if not merged:
        return {"mode": "none"}
    if merged == [(0, DAY_MINUTES)]:
        return {"mode": "all"}
    if len(merged) == 1:
        return {"mode": "range", "from": _clock(merged[0][0]), "to": _clock(merged[0][1])}
    return {"mode": "custom", "ranges": [[_clock(a), _clock(b)] for a, b in merged]}


def _parse_clock(text: object) -> int:
    try:
        hour, minute = (int(x) for x in str(text).split(":"))
    except ValueError as exc:
        raise ValueError(f"Not a time: {text!r} (HH:MM).") from exc
    if minute not in (0, 30) or not 0 <= hour <= 24 or (hour == 24 and minute):
        raise ValueError(f"Times go by half hours, 00:00 to 24:00 (got {text!r}).")
    return hour * 60 + minute


def hours_in(hours: dict) -> tuple[tuple[int, int], ...] | None:
    """The day's hours to write; None = keep what's there."""
    mode = hours.get("mode")
    if mode == "keep":
        return None
    if mode == "all":
        return ((0, DAY_MINUTES),)
    if mode == "none":
        return ()
    if mode == "range":
        start, end = _parse_clock(hours.get("from")), _parse_clock(hours.get("to"))
        if start >= end:
            raise ValueError("'from' must be before 'to'.")
        return ((start, end),)
    raise ValueError(f"Unknown hours mode {mode!r} (all, none, range, keep).")


def _member(child: str) -> str:
    try:
        return grants.member_id(child)
    except grants.UnknownChildError as exc:
        raise HTTPException(status_code=422, detail=str(exc), headers={"X-Error-Code": "not_linked"}) from exc


def bad_gateway(exc: FamilySafetyError) -> HTTPException:
    """The reason in English, and as a code Admin writes in the household's language (ADR-0051)."""
    code = (
        "signed_out" if isinstance(exc, FamilySafetyAuthError)
        else "refused" if isinstance(exc, FamilySafetyRefused)
        else "not_shown" if isinstance(exc, FamilySafetyNotShown) else None
    )
    return HTTPException(status_code=502, detail=str(exc), headers={"X-Error-Code": code} if code else None)


def _no_limit(minutes: int) -> int | None:
    return None if minutes >= DAY_MINUTES else minutes


def _override(client: FamilySafetyClient, member: str, now: datetime) -> Override:
    """For display only: unknown shows as neither locked nor extended."""
    try:
        return client.get_override(member, now)
    except FamilySafetyError:
        return Override(target="")


def _schedule(child: str, db: Session, client: FamilySafetyClient) -> ScheduleOut:
    member, now = _member(child), grants.local()
    schedule = client.get_schedule(member, now)
    override = _override(client, member, now)
    index = grants.weekday(now.date())
    minutes = [d.minutes for d in schedule.days]
    current = minutes[index]
    row = grants.open_raise(db, child, now.date())
    extra = None
    if row is not None and current in row.written_values() and current != row.original_minutes:
        minutes[index] = row.original_minutes
        midnight = datetime.combine(now.date() + timedelta(days=1), time(), now.tzinfo)
        extra = {"minutes": _no_limit(current), "until": midnight.isoformat()}
    if override.allowed_until is not None:
        extra = {"minutes": _no_limit(current), "until": override.allowed_until.astimezone(now.tzinfo).isoformat()}
    return ScheduleOut(
        child=child, limits_on=schedule.enabled,
        days=[DayOut(day=i, minutes=_no_limit(minutes[i]), hours=hours_out(d.hours))
              for i, d in enumerate(schedule.days)],
        today=TodayOut(
            day=index, minutes=_no_limit(current) if schedule.enabled else None,
            playable=not schedule.enabled or schedule.days[index].usable_after(grants.minute_of(now)) > 0,
            locked=override.locked, extra=extra,
        ),
    )


@router.get("/schedule", response_model=ScheduleOut)
def get_schedule(
    child: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilySafetyClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> ScheduleOut:
    try:
        return _schedule(child, db, client)
    except FamilySafetyError as exc:
        raise bad_gateway(exc) from exc


@router.put("/schedule", response_model=ScheduleOut)
def put_schedule(
    child: str, payload: ScheduleIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilySafetyClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> ScheduleOut:
    member = _member(child)
    if len(payload.days) != 7:
        raise HTTPException(status_code=422, detail="days must list the 7 days, Sunday first")
    try:
        wanted = []
        for day in payload.days:
            if day.minutes is not None and not 0 <= day.minutes < DAY_MINUTES:
                raise ValueError("minutes must be between 0 and 1439, or null for no limit")
            wanted.append((DAY_MINUTES if day.minutes is None else day.minutes, hours_in(day.hours)))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    with grants.write_lock:  # never interleave with a reward's read-then-write
        try:
            now = grants.local()
            index = grants.weekday(now.date())
            schedule = client.get_schedule(member, now)
            row = grants.open_raise(db, child, now.date())
            changes = {}
            for i, (minutes, hours) in enumerate(wanted):
                current = schedule.days[i]
                if i == index and row is not None and current.minutes in row.written_values():
                    if minutes == row.original_minutes:
                        minutes = current.minutes  # not touched by the parent: today's extra stays
                    else:
                        row.closed_at = datetime.now()  # the parent's own value: nothing to put back
                if minutes != current.minutes or (hours is not None and hours != current.hours):
                    changes[i] = (minutes, hours)
            if changes:
                client.set_days(member, schedule, changes, now)
            if payload.limits_on != schedule.enabled:
                client.set_enabled(member, schedule, payload.limits_on, now)
            db.commit()
        except FamilySafetyError as exc:
            db.rollback()
            raise bad_gateway(exc) from exc
    return get_schedule(child, db, client)


@router.put("/today", response_model=ScheduleOut)
def put_today(
    child: str, payload: TodayIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilySafetyClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> ScheduleOut:
    """Sets today's total, put back after midnight like a reward's -- or, with null, ends
    today's extra time now."""
    member = _member(child)
    if payload.minutes is not None and not 0 <= payload.minutes <= DAY_MINUTES:
        raise HTTPException(status_code=422, detail="minutes must be between 0 and 1440, or null")
    with grants.write_lock:
        try:
            now = grants.local()
            if payload.minutes is not None:
                grants.set_today(db, client, child, client.get_schedule(member, now), payload.minutes, now)
            else:
                row = grants.open_raise(db, child, now.date())
                if row is not None:
                    grants.put_back(db, client, row, now)
                override = _override(client, member, now)
                if override.allowed_until is not None and not override.locked:
                    client.cancel_override(member, override.target, now)
        except FamilySafetyError as exc:
            raise bad_gateway(exc) from exc
    return get_schedule(child, db, client)


@router.get("/apps")
def get_apps(child: str, client: FamilySafetyClient = Depends(get_reader)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """The child's Windows apps and their own limits (ADR-0082). Read-only: changing one is still to be
    tried on a real family. Read when a parent asks; nothing of the list is stored or logged."""
    member = _member(child)
    try:
        return {"child": child, "limits_on": client.get_app_limits_on(member), "apps": parse_apps(client.get_app_report(member))}
    except FamilySafetyError as exc:
        raise bad_gateway(exc) from exc


@router.get("/usage")
def get_usage(child: str, since: date, client: FamilySafetyClient = Depends(get_client)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """Seconds used per app and day on the child's PCs, for the backend's stats (ADR-0088). Two calls per
    day asked for, so never more than USAGE_DAYS_BACK of them, each made once a minute at most."""
    member, now = _member(child), grants.local()
    first = max(since, now.date() - timedelta(days=USAGE_DAYS_BACK))
    days = []
    try:
        for back in range((now.date() - first).days, -1, -1):
            day = now.date() - timedelta(days=back)
            days.append(pause.once(("usage", member, day), partial(_used_on, client, member, day, now)))
    except FamilySafetyError as exc:
        raise bad_gateway(exc) from exc
    return {"child": child, "days": days}


def _used_on(client: FamilySafetyClient, member: str, day: date, now: datetime) -> dict:
    start = datetime.combine(day, time(), now.tzinfo)
    end = start.replace(hour=23, minute=59, second=59)
    return {
        "day": day.isoformat(),
        "total_seconds": client.get_used_minutes(member, start, end) * 60,
        "apps": parse_usage(client.get_app_usage(member, start, end)),
    }


@router.get("/linked")
def get_linked(child: str) -> dict[str, bool]:
    """Whether this child has an account here. Asks nobody outside, so the kiosk can show its 🎮 at once."""
    return {"linked": settings.child(child) is not None}


@router.get("/today")
def get_today(child: str, client: FamilySafetyClient = Depends(get_reader)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """What the kiosk's 🎮 card shows for today. Read-only; nothing here is a credential."""
    member, now = _member(child), grants.local()
    try:
        schedule = client.get_schedule(member, now)
    except FamilySafetyError as exc:
        raise bad_gateway(exc) from exc
    today = schedule.days[grants.weekday(now.date())]
    midnight = datetime.combine(now.date(), time(), now.tzinfo)
    try:
        used = client.get_used_minutes(member, midnight, midnight.replace(hour=23, minute=59, second=59))
    except FamilySafetyError:
        used = None  # the limit and hours still show; only the figure is missing
    override = _override(client, member, now)
    limited = schedule.enabled and today.minutes < DAY_MINUTES
    clock_left = today.usable_after(grants.minute_of(now)) if schedule.enabled else DAY_MINUTES
    remaining = None
    if override.locked:
        remaining = 0
    elif limited and used is not None:
        remaining = min(max(0, today.minutes - used), clock_left)
    if override.allowed_until is not None and not override.locked:
        remaining = max(remaining or 0, int((override.allowed_until - now).total_seconds() // 60))
    return {
        "child": child,
        "limited": limited,
        "limit_minutes": today.minutes if limited else None,
        "hours": hours_out(today.hours) if schedule.enabled else {"mode": "all"},
        "playable": not schedule.enabled or bool(today.hours),
        "locked": override.locked,
        "played_minutes": used,
        "played_is_estimate": True,  # Microsoft's figure lags behind the PC
        "remaining_minutes": remaining,
    }
