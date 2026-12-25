"""A child's Steam playtime settings, for Admin (ADR-0048 follow-up).

Mirrors Steam's own "Playtime Limits" page so a parent never has to open Steam:
limits on/off, and for each day the allowed hours ("All day", "None", or a
range) and the time limit -- plus today's extra time (Steam's one-day
override). Parents only: the backend exposes these to Admin, never to the kiosk.

Every write is read back, like a grant: if Steam doesn't show what was sent,
the call fails (502) and nothing is reported as saved.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_reader, read_pin
from app.core.config import settings
from app.db.session import get_db
from app.services.baselines import ensure_baseline, played_days
from app.services.games import ensure_game_baselines, names, played_games
from app.services.grants import _grant_lock
from app.services.steam_client import (
    ALL_DAY_MASK,
    UNLIMITED_MINUTES,
    Playtime,
    PlaytimeDay,
    SteamAuthError,
    SteamClient,
    SteamError,
    hours_from_mask,
    mask_from_hours,
    next_midnight,
    parse_playtime,
    steam_weekday,
    today_limit,
    with_temporary,
    with_weekly,
    without_temporary,
)

router = APIRouter(prefix="/people/{child}", tags=["playtime"])


class Day(BaseModel):
    day: int  # 0 = Sunday ... 6 = Saturday (Steam's order)
    minutes: int | None  # None = no time limit
    hours: dict


class Today(BaseModel):
    day: int
    minutes: int | None  # what applies right now (override included); None = no limit
    hours: dict  # the allowed hours that apply right now (override included)
    playable: bool  # False when today's allowed hours are "None": minutes can't be used
    extra: dict | None  # running one-day override: {minutes, until}


class Schedule(BaseModel):
    child: str
    limits_on: bool
    days: list[Day]
    today: Today


class DayIn(BaseModel):
    minutes: int | None  # None = no time limit
    # {"mode": "all" | "none" | "range", "from": "HH:MM", "to": "HH:MM"}, or
    # {"mode": "keep"} to leave a day's hours exactly as Steam has them.
    hours: dict


class ScheduleIn(BaseModel):
    limits_on: bool
    days: list[DayIn]  # 7, Sunday first


class TodayIn(BaseModel):
    minutes: int | None  # today's total; None removes today's extra time


def _steamid(child: str) -> str:
    cfg = settings.child(child)
    if cfg is None:
        raise HTTPException(
            status_code=422, detail=f"Kiosk child {child!r} is not linked to a Steam account (Admin)",
            headers={"X-Error-Code": "not_linked"},
        )
    return cfg.steamid


def _now_local() -> datetime:
    return datetime.now(UTC).astimezone(ZoneInfo(settings.steam_timezone))


def _schedule(child: str, client: SteamClient) -> Schedule:
    p = client.get_playtime(_steamid(child))
    now = _now_local()
    index = steam_weekday(now)
    limit = today_limit(p, now)
    extra = None
    if limit.temporary:
        until = datetime.fromtimestamp(p.temporary_expires or 0, ZoneInfo(settings.steam_timezone))
        extra = {"minutes": limit.minutes, "until": until.isoformat()}
    windows = limit.windows if limit.windows is not None else p.days[index].windows
    return Schedule(
        child=child,
        limits_on=p.apply,
        days=[
            Day(day=i, minutes=None if (d.minutes is None or d.minutes >= UNLIMITED_MINUTES) else d.minutes,
                hours=hours_from_mask(d.windows))
            for i, d in enumerate(p.days)
        ],
        today=Today(day=index, minutes=limit.minutes, hours=hours_from_mask(windows), playable=not p.apply or windows != 0, extra=extra),
    )


def _today_follows(current: Playtime, days: list[PlaytimeDay], now: datetime) -> PlaytimeDay | None:
    """What today's running override becomes when the week changes, or None without one.

    An override holds its own hours and minutes, and Steam looks at nothing else until midnight: left
    alone, a new week would only count from tomorrow. So today takes the new hours, and the minutes
    earned or added stay on top of the new limit. Only hours a parent opened for today alone (« Autoriser
    quand même ») stay open, as long as today's own hours aren't what changed."""
    running = today_limit(current, now)
    if not running.temporary:
        return None
    old, new = current.days[steam_weekday(now)], days[steam_weekday(now)]
    opened = running.windows == ALL_DAY_MASK and old.windows not in (None, ALL_DAY_MASK)
    windows = running.windows if opened and new.windows == old.windows else new.windows
    minutes = UNLIMITED_MINUTES if running.minutes is None else running.minutes
    if new.minutes != old.minutes:
        if new.minutes is None or new.minutes >= UNLIMITED_MINUTES:
            minutes = UNLIMITED_MINUTES
        else:
            unlimited = old.minutes is None or old.minutes >= UNLIMITED_MINUTES
            extra = 0 if unlimited or running.minutes is None else max(0, running.minutes - old.minutes)
            minutes = min(new.minutes + extra, UNLIMITED_MINUTES)
    return PlaytimeDay(windows, minutes)


def _http_error(exc: SteamError) -> HTTPException:
    signed_out = {"X-Error-Code": "signed_out"} if isinstance(exc, SteamAuthError) else None
    return HTTPException(status_code=502, detail=str(exc), headers=signed_out)


@router.get("/schedule", response_model=Schedule)
def get_schedule(child: str, client: SteamClient = Depends(get_reader)) -> Schedule:  # noqa: B008 - FastAPI DI idiom
    try:
        return _schedule(child, client)
    except SteamError as exc:
        raise _http_error(exc) from exc


@router.put("/schedule", response_model=Schedule)
def put_schedule(
    child: str, payload: ScheduleIn, client: SteamClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> Schedule:
    steamid = _steamid(child)
    if len(payload.days) != 7:
        raise HTTPException(status_code=422, detail="days must list the 7 days, Sunday first")
    with _grant_lock:  # never interleave with a reward's read-modify-write
        try:
            current = client.get_playtime(steamid)
            days = []
            for incoming, existing in zip(payload.days, current.days, strict=True):
                if incoming.minutes is not None and not 0 <= incoming.minutes < UNLIMITED_MINUTES:
                    raise ValueError("minutes must be between 0 and 1439, or null for no limit")
                windows = existing.windows if incoming.hours.get("mode") == "keep" else mask_from_hours(incoming.hours)
                minutes = UNLIMITED_MINUTES if incoming.minutes is None else incoming.minutes
                days.append(PlaytimeDay(windows, minutes))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            fields = with_weekly(current, payload.limits_on, days)
            today = _today_follows(current, days, _now_local())
            if today is not None:
                expires = datetime.fromtimestamp(current.temporary_expires or 0, UTC)
                fields = with_temporary(parse_playtime(fields), today.minutes, today.windows, expires)
            client.set_settings(steamid, fields, read_pin())
            after = client.get_playtime(steamid)
        except SteamError as exc:
            raise _http_error(exc) from exc
        if after.apply != payload.limits_on or list(after.days) != days or (today is not None and after.temporary != today):
            raise HTTPException(
                status_code=502, detail="Steam accepted the change but doesn't show it.",
                headers={"X-Error-Code": "not_shown"},
            )
    return _schedule(child, client)


@router.get("/linked")
def get_linked(child: str) -> dict[str, bool]:
    """Whether this child has an account here. Asks nobody outside, so the kiosk can show its 🎮 at once."""
    return {"linked": settings.child(child) is not None}


@router.get("/today")
def get_today(
    child: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: SteamClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """What the kiosk's 🎮 card shows for today: allowed hours, today's limit, and an
    estimate of the minutes played and left. Read-only; nothing here is a credential."""
    steamid = _steamid(child)
    try:
        p = client.get_playtime(steamid)
    except SteamError as exc:
        raise _http_error(exc) from exc
    now = _now_local()
    limit = today_limit(p, now)
    windows = limit.windows if limit.windows is not None else p.days[steam_weekday(now)].windows
    played = None
    try:
        total = client.get_playtime_totals().get(steamid)
    except SteamError:
        total = None  # the limit and hours still show; only the estimate is missing
    if total is not None:
        baseline = ensure_baseline(db, child, now.date().isoformat(), total)
        played = max(0, total - baseline.total_seconds) // 60
    limited = p.apply and limit.minutes is not None
    return {
        "child": child,
        "limited": limited,
        "limit_minutes": limit.minutes if limited else None,
        "hours": hours_from_mask(windows) if p.apply else {"mode": "all"},
        "playable": not p.apply or windows != 0,
        "played_minutes": played,
        "played_is_estimate": True,
        "remaining_minutes": max(0, limit.minutes - played) if limited and played is not None else None,
    }


@router.put("/today", response_model=Schedule)
def put_today(
    child: str, payload: TodayIn, client: SteamClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> Schedule:
    """Sets today's total until midnight (Steam's one-day override, the same thing a
    reward writes) -- or, with null, ends today's extra time now."""
    steamid = _steamid(child)
    if payload.minutes is not None and not 0 <= payload.minutes <= UNLIMITED_MINUTES:
        raise HTTPException(status_code=422, detail="minutes must be between 0 and 1440, or null")
    with _grant_lock:
        try:
            current = client.get_playtime(steamid)
            now = _now_local()
            if payload.minutes is None:
                fields = without_temporary(current, now)
            else:
                windows = current.days[steam_weekday(now)].windows
                fields = with_temporary(current, payload.minutes, windows, next_midnight(settings.steam_timezone, now))
            client.set_settings(steamid, fields, read_pin())
            after = today_limit(client.get_playtime(steamid), now)
        except SteamError as exc:
            raise _http_error(exc) from exc
        expected = None if payload.minutes is not None and payload.minutes >= UNLIMITED_MINUTES else payload.minutes
        if payload.minutes is None and after.temporary or payload.minutes is not None and after.minutes != expected:
            raise HTTPException(
                status_code=502, detail="Steam accepted the change but doesn't show it.",
                headers={"X-Error-Code": "not_shown"},
            )
    return _schedule(child, client)


@router.get("/playtime/days")
def get_played_days(
    child: str,
    since: date,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[dict]:
    """Minutes played on each finished day since `since`, for the backend's family stats
    (ADR-0064). Read from the module's own daily baselines: no call to Steam."""
    _steamid(child)  # 422 for a child not linked to Steam, like the other endpoints
    return played_days(db, child, since)


@router.get("/usage")
def get_usage(
    child: str,
    since: date,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: SteamClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """Seconds played per game and day, today included, for the backend's stats (ADR-0088)."""
    steamid = _steamid(child)
    try:
        now = client.get_playtime_games().get(steamid)
    except SteamError as exc:
        raise _http_error(exc) from exc
    today = _now_local().date()
    if now is None:  # nothing played yet, or no longer in the family: not a day to count from
        return {"child": child, "days": [{"day": today.isoformat(), "total_seconds": 0, "apps": []}]}
    ensure_game_baselines(db, child, today, now)
    days = played_games(db, child, since, today, now)
    known = names(db, {appid for games in days.values() for appid in games})
    return {"child": child, "days": [
        {"day": day, "total_seconds": sum(games.values()),
         "apps": [{"id": str(appid), "label": known.get(appid), "icon": None, "seconds": s} for appid, s in sorted(games.items())]}
        for day, games in days.items()
    ]}
