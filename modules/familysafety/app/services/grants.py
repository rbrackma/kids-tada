"""Granting screen-time rewards in Microsoft Family Safety (ADR-0066).

A reward is "N more minutes on Windows today". How depends on
``FAMILYSAFETY_GRANT_METHOD``:

- ``daily`` (default): raise today's limit by N, and put it back after midnight
  (``restore_due_days``). Family Safety has no one-day limit, so "today" is an entry
  of the weekly schedule: the original is written down *before* Microsoft is asked.
- ``window``: unlock Windows from now for N minutes, after any extra time running.

Some days need a parent, so the grant is refused with ``NeedsParent`` and the
backend puts the reward on hold: no allowed hours left today, or Windows locked by a
parent. Their "allow anyway" (``allow_outside_hours``) then opens a window from now,
whatever the method. A parent's lock is never lifted any other way.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Grant, RaisedDay
from app.services.familysafety_client import (
    DAY_MINUTES,
    FamilySafetyAuthError,
    FamilySafetyClient,
    FamilySafetyError,
    Override,
    Schedule,
)

logger = logging.getLogger("uvicorn.error")

# Every read-then-write of a child's limits goes through this, so two rewards claimed
# at once, or a parent saving at that moment, can't overwrite each other.
write_lock = threading.Lock()


class UnknownChildError(Exception):
    pass


class NeedsParent(Exception):
    """`code` is the reason the backend keeps on the reward (HOLD_CODES there)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def local(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(ZoneInfo(settings.familysafety_timezone))


def weekday(day: date) -> int:
    """0 = Sunday, like the schedule."""
    return (day.weekday() + 1) % 7


def minute_of(moment: datetime) -> int:
    return moment.hour * 60 + moment.minute


def _naive_utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(tzinfo=None)


def member_id(child_id: str) -> str:
    child = settings.child(child_id)
    if child is None:
        raise UnknownChildError(f"Kiosk child {child_id!r} is not linked to a Family Safety account (Admin)")
    return child.member_id


def open_raise(db: Session, child_id: str, day: date) -> RaisedDay | None:
    row = db.get(RaisedDay, (child_id, day.isoformat()))
    return row if row is not None and row.closed_at is None else None


def set_today(db: Session, client: FamilySafetyClient, child_id: str, schedule: Schedule,
              minutes: int, now_local: datetime) -> None:
    """Writes today's limit, to be put back after midnight. Call with `write_lock` held."""
    index = weekday(now_local.date())
    current = schedule.days[index].minutes
    row = db.get(RaisedDay, (child_id, now_local.date().isoformat()))
    if row is None:
        row = RaisedDay(child_id=child_id, day=now_local.date().isoformat(), original_minutes=current, written="")
        db.add(row)
    elif row.closed_at is not None or current not in row.written_values() | {row.original_minutes}:
        # Put back already, or changed by a parent since: what's there now is the original.
        row.original_minutes, row.written, row.closed_at = current, "", None
    row.add_written(minutes)
    db.commit()  # before the write: a crash in between must not lose the original
    client.set_day(member_id(child_id), schedule, index, minutes, now=now_local)


def put_back(db: Session, client: FamilySafetyClient, row: RaisedDay, now_local: datetime) -> None:
    """Restores a raised day, unless a parent changed it since. With `write_lock` held."""
    member = member_id(row.child_id)
    schedule = client.get_schedule(member, now_local)
    index = weekday(date.fromisoformat(row.day))
    current = schedule.days[index].minutes
    if current != row.original_minutes and current in row.written_values():
        client.set_day(member, schedule, index, row.original_minutes, now=now_local)
        logger.info("Put %s's %s limit back to %s min", row.child_id, row.day, row.original_minutes)
    elif current != row.original_minutes:
        logger.warning("Not putting %s's %s limit back: it reads %s min, a parent changed it",
                       row.child_id, row.day, current)
    row.closed_at = _naive_utc(now_local)
    db.commit()


def _restore_due(db: Session, client: FamilySafetyClient, now_local: datetime, child_id: str | None = None) -> int:
    query = db.query(RaisedDay).filter(
        RaisedDay.closed_at.is_(None), RaisedDay.day < now_local.date().isoformat(),
    )
    if child_id is not None:
        query = query.filter(RaisedDay.child_id == child_id)
    done = 0
    for row in query.order_by(RaisedDay.day).all():
        try:
            put_back(db, client, row, now_local)
            done += 1
        except UnknownChildError:
            logger.warning("%s is no longer configured: its %s limit stays raised", row.child_id, row.day)
        except FamilySafetyError as exc:
            logger.warning("Putting %s's %s limit back failed, trying again later: %s", row.child_id, row.day, exc)
    return done


def restore_due_days(db: Session, client: FamilySafetyClient, now: datetime | None = None) -> int:
    """Puts back every day raised before today. On a timer and shortly after start-up."""
    with write_lock:
        return _restore_due(db, client, local(now))


def _read_override(client: FamilySafetyClient, member: str, now_local: datetime) -> Override | None:
    """None when Microsoft doesn't say. Only `daily` can live with that: a higher limit
    never lifts a lock."""
    try:
        return client.get_override(member, now_local)
    except FamilySafetyAuthError:
        raise
    except FamilySafetyError as exc:
        logger.warning("Can't tell whether Windows is locked: %s", exc)
        return None


def _open_window(client: FamilySafetyClient, member: str, override: Override, minutes: int,
                 now_local: datetime) -> datetime:
    start = max(now_local, override.allowed_until or now_local)
    until = start + timedelta(minutes=minutes)
    client.allow_until(member, override.target, until, now_local)
    return until


def grant_reward(
    db: Session, client: FamilySafetyClient, *, reward_id: str, child_id: str, minutes: int,
    allow_outside_hours: bool = False, now: datetime | None = None,
) -> Grant:
    """Grants the reward unless it already was (`reward_id` is the primary key)."""
    with write_lock:
        existing = db.get(Grant, reward_id)
        if existing is not None:
            logger.info("Reward %s already granted at %s, not granting twice", reward_id, existing.granted_at)
            return existing

        member = member_id(child_id)
        now_local = local(now)
        # A day still raised from last week would otherwise be taken as the normal limit.
        _restore_due(db, client, now_local, child_id)

        schedule = client.get_schedule(member, now_local)
        override = _read_override(client, member, now_local)
        today = schedule.days[weekday(now_local.date())]
        locked = override is not None and override.locked
        no_hours_left = schedule.enabled and today.usable_after(minute_of(now_local)) == 0

        grant = Grant(reward_id=reward_id, child_id=child_id, minutes=minutes, method="none")
        if locked or no_hours_left:
            if not allow_outside_hours:
                if locked:
                    raise NeedsParent("locked_by_parent", f"{child_id}'s PC is locked by a parent.")
                raise NeedsParent("not_playable_today", f"{child_id} has no allowed hours left today.")
            if override is None:
                raise FamilySafetyError("Can't open Windows: Microsoft doesn't say what it is called.")
            grant.method = "window"
            grant.expires_at = _naive_utc(_open_window(client, member, override, minutes, now_local))
        elif not schedule.enabled or today.minutes >= DAY_MINUTES:
            logger.info("Reward %s: %s has no Windows limit today, nothing to raise", reward_id, child_id)
        elif settings.familysafety_grant_method == "window":
            if override is None:
                raise FamilySafetyError("Can't open Windows: Microsoft doesn't say what it is called.")
            grant.method = "window"
            grant.expires_at = _naive_utc(_open_window(client, member, override, minutes, now_local))
        else:
            new_minutes = min(today.minutes + minutes, DAY_MINUTES)
            set_today(db, client, child_id, schedule, new_minutes, now_local)
            grant.method, grant.base_minutes, grant.new_minutes = "daily", today.minutes, new_minutes

        db.add(grant)
        db.commit()
        logger.info("Reward %s granted to %s: %s min (%s)", reward_id, child_id, minutes, grant.method)
        return grant
