"""Granting screen-time rewards in Steam (ADR-0048).

A reward is "N more minutes of Steam today" on the child's whole account --
Steam Families has no per-game time limit. The module reads today's effective
limit, raises it by N, then reads it back to make sure Steam really applied it
(an undocumented API can accept a write and do nothing). How it raises it
depends on ``STEAM_GRANT_METHOD``:

- ``temporary`` (default, verified in the spike): Steam's own one-day override
  until local midnight -- the same thing Steam writes when a parent approves a
  child's "more time" request. Steam drops it by itself; nothing to put back.
- ``weekly``: raise today's entry of the weekly schedule (the path
  ha-steam-parental proved), and put the original back after midnight
  (``restore_due_grants``), so next week's same day is unchanged.

**A day with no allowed hours** (Steam's "None") can't use extra minutes, so
such a grant is refused with ``NotPlayableToday`` -- the backend puts the
reward on hold for a parent to decide. A parent's override
(``allow_outside_hours``) then writes the one-day override with today's hours
opened ("All day"), whatever the method: Steam drops it at midnight, so the
weekly schedule is never touched. The same goes for a day whose hours are
**over**, when a parent gives more time in the evening (ADR-0077).
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Grant
from app.services.steam_client import (
    ALL_DAY_MASK,
    UNLIMITED_MINUTES,
    SteamClient,
    SteamError,
    next_midnight,
    steam_weekday,
    today_limit,
    with_temporary,
    with_weekly_day,
)

logger = logging.getLogger("uvicorn.error")

# Two rewards claimed at once must not both read the same base and overwrite each other.
_grant_lock = threading.Lock()


class UnknownChildError(Exception):
    pass


class NotPlayableToday(Exception):
    """Today's allowed hours are Steam's "None": extra minutes can't be used."""


def _naive_utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(tzinfo=None)


def _hours_over(windows: int | None, now_local: datetime) -> bool:
    """No allowed half hour left today, the current one included. None = all day."""
    slot = now_local.hour * 2 + now_local.minute // 30
    return windows is not None and windows >> slot == 0


def grant_reward(
    db: Session,
    client: SteamClient,
    *,
    reward_id: str,
    child_id: str,
    minutes: int,
    pin: str | None = None,
    now: datetime | None = None,
    allow_outside_hours: bool = False,
) -> Grant:
    """Grants the reward unless it already was (`reward_id` is the primary key)."""
    with _grant_lock:
        existing = db.get(Grant, reward_id)
        if existing is not None:
            logger.info("Reward %s already granted at %s, not granting twice", reward_id, existing.granted_at)
            return existing

        child = settings.child(child_id)
        if child is None:
            raise UnknownChildError(f"Kiosk child {child_id!r} is not linked to a Steam account (Admin)")

        method = settings.steam_grant_method
        now = now or datetime.now(UTC)
        now_local = now.astimezone(ZoneInfo(settings.steam_timezone))
        midnight = next_midnight(settings.steam_timezone, now)

        playtime = client.get_playtime(child.steamid)
        base = today_limit(playtime, now_local)
        windows_today = base.windows if base.temporary else playtime.days[steam_weekday(now_local)].windows
        no_hours_today = playtime.apply and windows_today == 0
        if no_hours_today and not allow_outside_hours:
            raise NotPlayableToday(
                f"{child_id} has no allowed hours today (Steam's \"None\"): a parent must decide."
            )
        grant = Grant(
            reward_id=reward_id, child_id=child_id, steamid=child.steamid, minutes=minutes,
            base_minutes=base.minutes, method=method,
        )

        if no_hours_today or (allow_outside_hours and playtime.apply and _hours_over(windows_today, now_local)):
            # A parent's override: open today's hours too, in the one-day override only.
            if base.minutes is None and not no_hours_today:
                new_minutes = UNLIMITED_MINUTES  # only the hours were in the way
            else:
                new_minutes = min((base.minutes or 0) + minutes, UNLIMITED_MINUTES)
            client.set_settings(
                child.steamid, with_temporary(playtime, new_minutes, ALL_DAY_MASK, midnight), pin,
            )
            grant.method, grant.expires_at = "temporary", _naive_utc(midnight)
            after = today_limit(client.get_playtime(child.steamid), now_local)
            expected = None if new_minutes >= UNLIMITED_MINUTES else new_minutes
            if after.minutes != expected or after.windows != ALL_DAY_MASK:
                raise SteamError(f"Steam accepted the override but today reads {after}.")
            grant.new_minutes = new_minutes
            logger.info("Reward %s: parent override, %s may play today: %s min, all day",
                        reward_id, child_id, new_minutes)
        elif base.minutes is None:
            logger.info("Reward %s: %s has no limit today, nothing to raise -- recorded, Steam untouched",
                        reward_id, child_id)
        else:
            new_minutes = min(base.minutes + minutes, UNLIMITED_MINUTES)
            if method == "weekly":
                index = steam_weekday(now_local)
                # A second reward today must restore to the day's *first* original, not to
                # the already-raised value the first reward left behind.
                earlier = (
                    db.query(Grant)
                    .filter(Grant.steamid == child.steamid, Grant.method == "weekly", Grant.day_index == index,
                            Grant.restored_at.is_(None), Grant.restore_at == _naive_utc(midnight))
                    .order_by(Grant.granted_at)
                    .first()
                )
                original = earlier.original_minutes if earlier else playtime.days[index].minutes
                client.set_settings(child.steamid, with_weekly_day(playtime, index, new_minutes), pin)
                grant.day_index, grant.original_minutes, grant.restore_at = index, original, _naive_utc(midnight)
            else:
                client.set_settings(child.steamid, with_temporary(playtime, new_minutes, base.windows, midnight), pin)
                grant.expires_at = _naive_utc(midnight)

            expected = None if new_minutes >= UNLIMITED_MINUTES else new_minutes
            after = today_limit(client.get_playtime(child.steamid), now_local)
            if after.minutes != expected:
                raise SteamError(
                    f"Steam accepted the {method} write but today's limit for {child_id} reads "
                    f"{after.minutes} min, not {expected}."
                )
            grant.new_minutes = new_minutes
            logger.info("Reward %s: %s's Steam limit today %s -> %s min (%s)",
                        reward_id, child_id, base.minutes, new_minutes, method)

        db.add(grant)
        db.commit()
        return grant


def restore_due_grants(
    db: Session, client: SteamClient, pin: str | None = None, now: datetime | None = None,
) -> int:
    """Puts back every weekly cap a `weekly` grant raised, once its midnight has passed.
    Runs on a timer and shortly after start-up, so a crash never leaves a day raised.
    If a parent changed that day's cap since, their value wins: it's left alone."""
    now_naive = _naive_utc(now or datetime.now(UTC))
    due = (
        db.query(Grant)
        .filter(Grant.method == "weekly", Grant.restored_at.is_(None), Grant.restore_at <= now_naive)
        .order_by(Grant.granted_at)
        .all()
    )
    groups: dict[tuple[str, int, datetime], list[Grant]] = defaultdict(list)
    for grant in due:
        groups[(grant.steamid, grant.day_index, grant.restore_at)].append(grant)

    restored = 0
    for (steamid, index, _), grants in groups.items():
        original = grants[0].original_minutes
        last_written = grants[-1].new_minutes
        try:
            playtime = client.get_playtime(steamid)
            current = playtime.days[index].minutes
            if current == last_written and original is not None:
                client.set_settings(steamid, with_weekly_day(playtime, index, original), pin)
                logger.info("Restored %s's weekly cap (day %s) to %s min", steamid, index, original)
            else:
                logger.warning("Not restoring %s's day %s: it reads %s, not the %s we wrote -- "
                               "a parent changed it, their value stays", steamid, index, current, last_written)
        except SteamError:
            logger.exception("Restoring %s's day %s failed, will retry next check", steamid, index)
            continue
        for grant in grants:
            grant.restored_at = now_naive
        db.commit()
        restored += len(grants)
    return restored
