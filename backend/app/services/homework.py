"""Homework on the kiosk: what to show, and what a tick is worth (ADR-0023).

The backend talks to a homework *provider module* over the contract in
ADR-0022 and never to a school system directly — nothing in this file knows
what Pronote is. A household with no provider configured
(`HOMEWORK_PROVIDER_URL` empty) simply has the feature switched off.

Display policy, in one place:

* Anything overdue and still undone is always visible. Late homework should
  never be something a child has to go looking for. Past homework that is
  already done is dropped — it is history, not a to-do list.
* Everything up to the **base cutoff** is always visible, and the child cannot
  collapse below it. The base cutoff is the *next day that actually has
  homework*, never merely tomorrow: asked on a Friday, "tomorrow" is a
  Saturday with nothing due, and Monday's work — the whole point of the
  question — would sit hidden behind the work-ahead offer.
  `HOMEWORK_BASE_HORIZON_DAYS` is the floor of that window, not its definition.
* Past the base cutoff, the child reveals further days themselves, and
  completing that further-out homework pays the work-ahead bonus, which is the
  incentive to do it.
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinTransaction, HomeworkCompletion, HomeworkSettings
from app.services import history
from app.services.coins import get_balance, get_todays_earned

logger = logging.getLogger("uvicorn.error")

# The provider does its own upstream I/O (an ENT login can take seconds), but
# the kiosk is a touchscreen a child is standing in front of — better a fast
# "not available" than a spinner.
_TIMEOUT_SECONDS = 8.0

# How far back to ask for, so overdue homework keeps showing up.
_OVERDUE_LOOKBACK_DAYS = 14


class ProviderUnavailableError(Exception):
    """The homework module could not be reached, or answered badly."""


class HomeworkNotFoundError(Exception):
    """No such homework for this child, inside the window we serve."""


class AlreadyCompletedError(Exception):
    """This homework was already ticked off."""


class AlreadyUndoneError(Exception):
    """This completion was already reversed."""


class HomeworkNotOwnedError(Exception):
    """This completion belongs to a different child."""


# A mistaken tap should not cost a child the coins for genuinely doing the work,
# so an item can pay out again after an undo. It caps there: without a limit,
# undo/redo would be an unlimited coin tap for anyone who noticed (ADR-0024).
MAX_AWARDS_PER_ITEM = 2

DEFAULT_AHEAD_BONUS_COINS = 1
_SETTINGS_ID = "global"


@dataclass
class HomeworkItem:
    id: str
    subject: str
    color: str
    description: str
    due_date: date
    done: bool
    # Due beyond the always-visible horizon, so it earns the work-ahead bonus.
    ahead: bool
    coin_value: int
    # External web links the provider found on the item (videos, pages). The
    # kiosk only flags them -- it is not a browser.
    links: list[str] = field(default_factory=list)


@dataclass
class HomeworkView:
    items: list[HomeworkItem]
    # Extra days the child has revealed *past the base cutoff* — the reveal is
    # measured from "what I have to do anyway", not from today, so it means the
    # same thing on a Friday as on a Tuesday.
    revealed_extra_days: int
    max_extra_days: int
    ahead_bonus_coins: int
    # How many further undone items exist past what is currently revealed —
    # this is what the kiosk's "load more" control is offering, and showing the
    # count is most of the incentive.
    available_beyond: int


def provider_enabled() -> bool:
    return bool(settings.homework_provider_url)


def provider_location() -> tuple[str, int] | None:
    """Which school module serves homework, as (container, port), for the Admin.

    Pronote or Schulmanager (ADR-0055). Admin names the container when it doesn't
    answer, and calls it through app/api/module_gate.py.
    """
    if not settings.homework_provider_url:
        return None
    parsed = urlparse(settings.homework_provider_url)
    if parsed.port is None or not parsed.hostname:
        return None
    return parsed.hostname, parsed.port


def _today_local() -> date:
    """Today in the household's timezone — see services/tasks.py::_today_local
    for why `date.today()` is wrong in a container."""
    return datetime.now(ZoneInfo(settings.timezone)).date()


def _clamp_extra_days(requested: int | None) -> int:
    return max(0, min(requested or 0, max(0, settings.homework_max_extra_days)))


def _get(path: str, params: dict | None = None):
    url = f"{settings.homework_provider_url.rstrip('/')}{path}"
    try:
        response = httpx.get(url, params=params or {}, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailableError(str(exc)) from exc


def provider_covers_child(child_id: str) -> bool:
    """Whether the provider actually has an account for this child.

    One household can easily have a child at a school the provider does not
    cover (or no school account at all) — they should see no homework section
    at all, not an empty one that reads as "nothing to do".
    """
    data = _get("/provider")
    return any(c.get("id") == child_id for c in data.get("children", []))


def _post(path: str, payload: dict) -> dict:
    url = f"{settings.homework_provider_url.rstrip('/')}{path}"
    try:
        response = httpx.post(url, json=payload, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailableError(str(exc)) from exc


def _fetch_window(child_id: str, today: date) -> list[dict]:
    """Everything the provider has for this child, out to the furthest the
    child could possibly reveal."""
    horizon = max(0, settings.homework_base_horizon_days) + max(0, settings.homework_max_extra_days)
    return _get(
        "/homework",
        {
            "child_id": child_id,
            "due_from": (today - timedelta(days=_OVERDUE_LOOKBACK_DAYS)).isoformat(),
            "due_to": (today + timedelta(days=horizon)).isoformat(),
        },
    )


def _base_cutoff(items: list[HomeworkItem], today: date) -> date:
    """The last due date that is always visible.

    Normally today + the configured floor, but when nothing is actually due in
    that window it stretches to the next day that *does* have undone homework.
    That is what makes "next day's homework is always shown" true on a Friday,
    when the literal next day is a Saturday with nothing on it.
    """
    floor = today + timedelta(days=max(0, settings.homework_base_horizon_days))
    upcoming = sorted({i.due_date for i in items if not i.done and i.due_date > today})
    if not upcoming or upcoming[0] <= floor:
        return floor
    return upcoming[0]


def _reverse(db: Session, row: HomeworkCompletion, reason: str) -> int:
    """Mark one completion undone and give back its coins. Returns coins removed.

    The `undone_at IS NULL` filter is the concurrency guard: two kiosk columns
    polling the same child at once must not both post a reversal. Whichever
    UPDATE matches zero rows lost the race and does nothing.
    """
    removed = row.coins_awarded or 0
    updated = (
        db.query(HomeworkCompletion)
        .filter(HomeworkCompletion.id == row.id, HomeworkCompletion.undone_at.is_(None))
        .update({"undone_at": datetime.now(UTC)}, synchronize_session=False)
    )
    if not updated:
        db.rollback()
        return 0
    if removed:
        db.add(
            CoinTransaction(
                child_id=row.child_id,
                task_occurrence_id=None,
                amount=-removed,
                reason=reason,
            )
        )
    db.commit()
    return removed


def _reconcile_upstream_unticks(db: Session, child_id: str, raws: list[dict]) -> None:
    """Reverse completions that have since been un-ticked upstream (ADR-0024).

    This is the "I fixed it in Pronote" path. The trap it has to avoid is the
    window right after a kiosk tick, when the provider legitimately still
    reports `done: false` because its own push has not landed — reversing then
    would undo the child's tick seconds after they made it. `pending_sync` is
    exactly that signal, so an item is only treated as a genuine correction
    once the provider says nothing is queued for it.
    """
    by_id = {raw["id"]: raw for raw in raws}
    open_rows = (
        db.query(HomeworkCompletion)
        .filter(
            HomeworkCompletion.child_id == child_id,
            HomeworkCompletion.undone_at.is_(None),
        )
        .all()
    )
    for row in open_rows:
        raw = by_id.get(row.id)
        # Not in this window any more (aged out, or withdrawn by a teacher):
        # no evidence either way, so leave the completion and its coins alone.
        if raw is None or raw["done"] or raw.get("pending_sync"):
            continue
        logger.info("Homework %s was un-ticked upstream — reversing its coins", row.id)
        _reverse(db, row, reason="homework_undo_upstream")


def _build(db: Session, child_id: str, today: date) -> tuple[list[HomeworkItem], date]:
    """Every item the provider knows about, priced, plus the base cutoff."""
    raws = _fetch_window(child_id, today)
    _reconcile_upstream_unticks(db, child_id, raws)

    # A local completion is authoritative for what the child sees: the provider
    # may not have caught up yet (its own push can still be queued), and a
    # ticked item flipping back to un-ticked on the next poll would be worse
    # than briefly disagreeing with the school's system. Reversed completions
    # are excluded, which is what puts an undone item back on the to-do list.
    completed_ids = {
        row.id
        for row in db.query(HomeworkCompletion.id).filter(
            HomeworkCompletion.child_id == child_id,
            HomeworkCompletion.undone_at.is_(None),
        )
    }

    items = [
        HomeworkItem(
            id=raw["id"],
            subject=raw["subject"],
            color=raw["color"],
            description=raw["description"],
            due_date=date.fromisoformat(raw["due_date"]),
            done=raw["done"] or raw["id"] in completed_ids,
            ahead=False,
            coin_value=settings.homework_coin_value,
            # Optional in the provider contract: older providers simply omit it.
            links=[u for u in (raw.get("links") or []) if isinstance(u, str)],
        )
        for raw in raws
    ]

    cutoff = _base_cutoff(items, today)
    ahead_bonus = get_ahead_bonus(db)
    for item in items:
        item.ahead = item.due_date > cutoff
        item.coin_value = settings.homework_coin_value + (ahead_bonus if item.ahead else 0)
    return items, cutoff


def get_ahead_bonus(db: Session) -> int:
    """Extra coins for homework done in advance. 0: none, the child can still look further ahead."""
    row = db.get(HomeworkSettings, _SETTINGS_ID)
    return DEFAULT_AHEAD_BONUS_COINS if row is None else row.ahead_bonus_coins


def set_ahead_bonus(db: Session, coins: int) -> None:
    db.merge(HomeworkSettings(id=_SETTINGS_ID, ahead_bonus_coins=coins))
    db.commit()


def get_homework(db: Session, child_id: str, extra_days: int | None = None) -> HomeworkView:
    """The homework this child should see right now, per the display policy."""
    today = _today_local()
    extra = _clamp_extra_days(extra_days)
    items, base_cutoff = _build(db, child_id, today)
    visible_cutoff = base_cutoff + timedelta(days=extra)

    visible = [
        i
        for i in items
        # Finished homework from before today is history, not a to-do list.
        if i.due_date <= visible_cutoff and not (i.done and i.due_date < today)
    ]
    beyond = sum(1 for i in items if i.due_date > visible_cutoff and not i.done)

    visible.sort(key=lambda i: (i.due_date, i.subject))
    return HomeworkView(
        items=visible,
        revealed_extra_days=extra,
        max_extra_days=max(0, settings.homework_max_extra_days),
        ahead_bonus_coins=get_ahead_bonus(db),
        available_beyond=beyond,
    )


def complete_homework(db: Session, child_id: str, homework_id: str) -> tuple[int, int, int, int]:
    """Tick one homework item off: upstream first, then coins.

    The provider is told before anything is recorded locally, so coins are only
    ever awarded for a completion the provider actually accepted. The provider
    is responsible for getting it to the school's system from there — including
    queueing it if that system is unreachable.

    Returns (coins_awarded, balance, coins_gained_today, coins_lost_today).
    """
    today = _today_local()
    items, _ = _build(db, child_id, today)
    item = next((i for i in items if i.id == homework_id), None)
    if item is None:
        raise HomeworkNotFoundError(homework_id)

    row = db.get(HomeworkCompletion, homework_id)
    if row is not None and row.undone_at is None:
        raise AlreadyCompletedError(homework_id)

    _post(f"/homework/{homework_id}/completion", {"done": True})

    if row is None:
        awarded = item.coin_value
        db.add(
            HomeworkCompletion(
                id=item.id,
                child_id=child_id,
                subject=item.subject,
                due_date=item.due_date,
                coins_awarded=awarded,
                ahead_of_horizon=item.ahead,
                times_awarded=1,
            )
        )
    else:
        # Completing again after a reversal. Paying out a second time is the
        # point — the first tick was a mistake, not the work — but the cap
        # stops an undo/redo loop becoming a coin tap.
        awarded = item.coin_value if row.times_awarded < MAX_AWARDS_PER_ITEM else 0
        row.undone_at = None
        row.completed_at = datetime.now(UTC)
        row.due_date = item.due_date
        row.ahead_of_horizon = item.ahead
        row.coins_awarded = awarded  # what a later undo would reverse
        row.times_awarded += 1 if awarded else 0

    if awarded:
        db.add(
            CoinTransaction(
                child_id=child_id,
                # Homework is not a task occurrence, so this stays null — the
                # unique constraint that guards chore awards does not apply, and
                # idempotency comes from homework_completions' primary key instead.
                task_occurrence_id=None,
                amount=awarded,
                reason="homework_ahead" if item.ahead else "homework_completion",
            )
        )
    try:
        db.commit()
    except IntegrityError:
        # A concurrent double-tap got there first; the upstream tick is
        # idempotent, so the only thing to undo is our own award.
        db.rollback()
        raise AlreadyCompletedError(homework_id) from None

    return awarded, get_balance(db, child_id), *get_todays_earned(db, child_id)


def undo_homework(db: Session, child_id: str, homework_id: str) -> tuple[int, int, int, int]:
    """Parent reverses a mistaken tick from Admin (ADR-0024).

    The upstream system is told first, so the school's own checkbox matches
    what the kiosk now shows — the same ordering as completion, and for the
    same reason: never move coins for something upstream did not accept.

    Returns (coins_removed, balance, coins_gained_today, coins_lost_today).
    """
    row = db.get(HomeworkCompletion, homework_id)
    if row is None:
        raise HomeworkNotFoundError(homework_id)
    if row.child_id != child_id:
        raise HomeworkNotOwnedError(homework_id)
    if row.undone_at is not None:
        raise AlreadyUndoneError(homework_id)

    _post(f"/homework/{homework_id}/completion", {"done": False})
    removed = _reverse(db, row, reason="homework_undo")

    return removed, get_balance(db, child_id), *get_todays_earned(db, child_id)


def list_completions(
    db: Session, limit: int = 50, scope: str | None = None,
    before: datetime | None = None, before_id: str | None = None, child_id: str | None = None,
) -> list[HomeworkCompletion]:
    """Most recent homework completions, of one child or of all, for Admin, newest first.

    `scope` "current" (ticked today) or "history" (before today); None, both. `before` /
    `before_id` continue a page where the last one stopped: its last row's completion time and
    id, the id breaking ties (ADR-0053). The id is the provider's string, hence the time cursor.
    """
    from app.services.coins import start_of_today_utc_naive

    query = db.query(HomeworkCompletion).filter(
        history.not_hidden(history.HOMEWORK, HomeworkCompletion.id)
    )
    if child_id is not None:
        query = query.filter(HomeworkCompletion.child_id == child_id)
    if scope == "current":
        query = query.filter(HomeworkCompletion.completed_at >= start_of_today_utc_naive())
    elif scope == "history":
        query = query.filter(HomeworkCompletion.completed_at < start_of_today_utc_naive())
    if before is not None:
        earlier = HomeworkCompletion.completed_at < before
        if before_id is not None:
            earlier = or_(earlier, and_(HomeworkCompletion.completed_at == before,
                                        HomeworkCompletion.id < before_id))
        query = query.filter(earlier)
    return (
        query.order_by(HomeworkCompletion.completed_at.desc(), HomeworkCompletion.id.desc())
        .limit(limit)
        .all()
    )


def count_completion_history(db: Session, child_id: str | None = None) -> int:
    from app.services.coins import start_of_today_utc_naive

    query = db.query(HomeworkCompletion).filter(
        history.not_hidden(history.HOMEWORK, HomeworkCompletion.id),
        HomeworkCompletion.completed_at < start_of_today_utc_naive(),
    )
    return (query if child_id is None else query.filter(HomeworkCompletion.child_id == child_id)).count()


def delete_completion_from_history(db: Session, homework_id: str) -> None:
    """Off Admin's list only: the row is what says this homework is done and already paid."""
    if db.get(HomeworkCompletion, homework_id) is None:
        raise HomeworkNotFoundError(homework_id)
    history.hide(db, history.HOMEWORK, [homework_id])
    db.commit()


def delete_completion_history(db: Session, child_id: str | None = None) -> int:
    """Every completion from before today, of one child or of all."""
    from app.services.coins import start_of_today_utc_naive

    old = db.query(HomeworkCompletion.id).filter(HomeworkCompletion.completed_at < start_of_today_utc_naive())
    if child_id is not None:
        old = old.filter(HomeworkCompletion.child_id == child_id)
    deleted = history.hide(db, history.HOMEWORK, [row.id for row in old])
    db.commit()
    return deleted
