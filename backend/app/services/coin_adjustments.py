"""Direct admin coin adjustments — take effect immediately, no child interaction.

Unlike a bonus (which the child must tap to claim) or a task completion (tied
to a Google Task), an adjustment is posted straight to the ledger the moment a
parent submits it — for correcting a mistake or applying a consequence right
away, positive or negative. Same append-only CoinTransaction ledger as
everything else (ADR-0003-style), with `task_occurrence_id` left null exactly
as the model's own docstring anticipated.
"""
from datetime import timedelta
from typing import Literal

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinTransaction
from app.services.coins import get_balance, get_todays_earned, start_of_today_utc_naive
from app.services.tasks import UnknownChildError

DEFAULT_REASON = "admin_adjustment"

When = Literal["today", "yesterday"]


def adjust_coins(
    db: Session, child_id: str, amount: int, reason: str | None = None, when: When = "today"
) -> tuple[int, int, int, int]:
    """Apply an immediate coin adjustment. Returns (amount_applied, new_balance,
    coins_gained_today, coins_lost_today).

    `amount` may be positive (add) or negative (remove) but not zero — raises
    ValueError otherwise. A pooled child (ADR-0013) can be posted against
    directly: get_balance()'s pooling scope means the family total moves by
    `amount` either way, regardless of which pooled child the row ends up
    attributed to.

    `when` backdates the ledger row to yesterday rather than now — the total
    balance moves the same either way, but a "yesterday" adjustment is excluded
    from get_todays_earned()'s "+N today" count on the kiosk. Lets a parent
    correct or dock something that happened yesterday without the kid seeing
    today's own count swing for a reason unrelated to today (ADR-0016-style
    day-scoping, same idea as bonuses/tasks).
    """
    if not any(c.id == child_id for c in settings.children):
        raise UnknownChildError(child_id)
    if amount == 0:
        raise ValueError("Adjustment amount must not be zero")

    created_at = start_of_today_utc_naive() - timedelta(hours=12) if when == "yesterday" else None

    transaction = CoinTransaction(
        child_id=child_id, task_occurrence_id=None, amount=amount,
        reason=(reason or DEFAULT_REASON).strip() or DEFAULT_REASON,
    )
    if created_at is not None:
        transaction.created_at = created_at
    db.add(transaction)
    db.commit()
    return amount, get_balance(db, child_id), *get_todays_earned(db, child_id)
