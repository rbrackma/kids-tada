"""Idempotent coin award — each (child_id, task_occurrence_id) yields at most one award."""
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Query, Session

from app.core.config import settings
from app.models import CoinTransaction


def award_coin(db: Session, child_id: str, task_occurrence_id: str, coin_value: int = 1) -> bool:
    """Return True if coin was awarded; False if already awarded for this occurrence.

    Idempotency is enforced by the DB's unique (child_id, task_occurrence_id)
    constraint, not a check-then-insert — so concurrent duplicate requests
    (ADR-0008) can't both slip through.
    """
    db.add(CoinTransaction(
        child_id=child_id,
        task_occurrence_id=task_occurrence_id,
        amount=coin_value,
        reason="task_completion",
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True


def _scoped_to_child(query: Query, child_id: str) -> Query:
    """Filter a coin_transactions query to one child, or their whole coin pool.

    Shared logic behind get_balance() and get_todays_earned() — a pooled child
    (ADR-0013) is scoped to every pooled child's rows, never just their own.
    Also used for both legs (gained/lost) of get_todays_earned()'s breakdown.
    """
    child = next((c for c in settings.children if c.id == child_id), None)
    if child and child.coin_pool:
        pooled_ids = [c.id for c in settings.children if c.coin_pool]
        return query.filter(CoinTransaction.child_id.in_(pooled_ids))
    return query.filter(CoinTransaction.child_id == child_id)


def pooled_child_ids() -> list[str]:
    """Ids of every child configured with a shared coin pool (ADR-0013)."""
    return [c.id for c in settings.children if c.coin_pool]


def get_common_balance(db: Session) -> int:
    """Coins in the shared family pool — the balance a reward assigned to the
    "common bucket" (rather than one specific child) is redeemed against.

    Same underlying sum as get_balance() for any individual pooled child (the
    whole point of ADR-0013 pooling is that they're all the same number), just
    computed without needing to name one.
    """
    query = db.query(func.coalesce(func.sum(CoinTransaction.amount), 0))
    return int(query.filter(CoinTransaction.child_id.in_(pooled_child_ids())).scalar())


def get_balance(db: Session, child_id: str) -> int:
    """Current coin balance.

    Children who share a coin pool (ADR-0013) see the combined total of every
    pooled child's transactions, not just their own — so a day where one child
    completes fewer tasks than another doesn't show up as a smaller number.
    A child not in the pool (e.g. one still being onboarded) always sees only
    their own transactions, and is never counted into anyone else's total.
    """
    query = db.query(func.coalesce(func.sum(CoinTransaction.amount), 0))
    return int(_scoped_to_child(query, child_id).scalar())


def start_of_today_utc_naive() -> datetime:
    """Midnight in the household's local timezone (TIMEZONE setting), as a naive
    UTC datetime — matching how CoinTransaction.created_at and CoinBonus.created_at
    are stored (SQLite's CURRENT_TIMESTAMP is naive UTC, not local time).
    """
    local_midnight = datetime.now(ZoneInfo(settings.timezone)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return local_midnight.astimezone(UTC).replace(tzinfo=None)


def get_todays_earned(db: Session, child_id: str) -> tuple[int, int]:
    """Coins gained and coins lost today (household local day), as two separate,
    non-negative totals — not netted against each other. A big same-day loss
    (a reward redemption, a countdown penalty) would otherwise cancel out
    what was actually earned and show a confusing net figure like "-195" on
    the kiosk/Admin "today" summary.

    Same pooling scope as get_balance(): a pooled child sees today's combined
    totals for the whole pool. Returns (gained, lost).
    """
    today_filter = CoinTransaction.created_at >= start_of_today_utc_naive()
    gained_query = db.query(func.coalesce(func.sum(CoinTransaction.amount), 0)).filter(
        today_filter, CoinTransaction.amount > 0
    )
    lost_query = db.query(func.coalesce(func.sum(CoinTransaction.amount), 0)).filter(
        today_filter, CoinTransaction.amount < 0
    )
    gained = int(_scoped_to_child(gained_query, child_id).scalar())
    lost = int(_scoped_to_child(lost_query, child_id).scalar())
    return gained, -lost
