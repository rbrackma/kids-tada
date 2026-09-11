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
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinTransaction, HomeworkCompletion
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


def _build(db: Session, child_id: str, today: date) -> tuple[list[HomeworkItem], date]:
    """Every item the provider knows about, priced, plus the base cutoff."""
    raws = _fetch_window(child_id, today)

    # A local completion is authoritative for what the child sees: the provider
    # may not have caught up yet (its own push can still be queued), and a
    # ticked item flipping back to un-ticked on the next poll would be worse
    # than briefly disagreeing with the school's system.
    completed_ids = {
        row.id
        for row in db.query(HomeworkCompletion.id).filter(HomeworkCompletion.child_id == child_id)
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
        )
        for raw in raws
    ]

    cutoff = _base_cutoff(items, today)
    for item in items:
        item.ahead = item.due_date > cutoff
        item.coin_value = settings.homework_coin_value + (
            settings.homework_ahead_bonus_coins if item.ahead else 0
        )
    return items, cutoff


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
        ahead_bonus_coins=settings.homework_ahead_bonus_coins,
        available_beyond=beyond,
    )


def complete_homework(db: Session, child_id: str, homework_id: str) -> tuple[int, int, int]:
    """Tick one homework item off: upstream first, then coins.

    The provider is told before anything is recorded locally, so coins are only
    ever awarded for a completion the provider actually accepted. The provider
    is responsible for getting it to the school's system from there — including
    queueing it if that system is unreachable.

    Returns (coins_awarded, balance, coins_today).
    """
    today = _today_local()
    items, _ = _build(db, child_id, today)
    item = next((i for i in items if i.id == homework_id), None)
    if item is None:
        raise HomeworkNotFoundError(homework_id)

    if db.get(HomeworkCompletion, homework_id) is not None:
        raise AlreadyCompletedError(homework_id)

    _post(f"/homework/{homework_id}/completion", {"done": True})

    db.add(
        HomeworkCompletion(
            id=item.id,
            child_id=child_id,
            subject=item.subject,
            due_date=item.due_date,
            coins_awarded=item.coin_value,
            ahead_of_horizon=item.ahead,
        )
    )
    db.add(
        CoinTransaction(
            child_id=child_id,
            # Homework is not a task occurrence, so this stays null — the
            # unique constraint that guards chore awards does not apply, and
            # idempotency comes from homework_completions' primary key instead.
            task_occurrence_id=None,
            amount=item.coin_value,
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

    return item.coin_value, get_balance(db, child_id), get_todays_earned(db, child_id)
