"""Reward catalog management — a parent-maintained ordered list a child (or the
whole family) works toward.

Unlike bonuses, a reward isn't claimed by the child at all: a parent decides in
person when a child has "spent" their coins on something from the list and taps
"use the coins for this" (redeem_reward) to make it official. Each reward's
coin_cost is compared independently against its owner's current balance — not
cumulative — so several rewards can be affordable at once, and a parent can
freely retune any coin_cost at any time without touching the others.

A reward's owner (`child_id`) is either a real configured child, or the
reserved COMMON_BUCKET_ID — a reward the whole family works toward together,
redeemed against the shared coin pool (ADR-0013) rather than one child's own
balance. COMMON_BUCKET_ID can never collide with a real child id: those come
from CHILD_N_ID in .env, which the household controls.
"""
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinTransaction, Reward, RewardPurchase
from app.services.coins import pooled_child_ids
from app.services.tasks import UnknownChildError

COMMON_BUCKET_ID = "common"


class RewardNotFoundError(Exception):
    """No Reward row matches this id."""


class RewardAlreadyRedeemedError(Exception):
    """Redeem (or delete) called on a reward that's already redeemed."""


class RewardNotRedeemedError(Exception):
    """Undo-redeem called on a reward that was never redeemed."""


def _validate_owner(child_id: str) -> None:
    if child_id == COMMON_BUCKET_ID:
        if not pooled_child_ids():
            raise ValueError(
                "No shared coin pool is configured — the common bucket needs at least "
                "one child with CHILD_N_COIN_POOL (or COIN_MODE=shared)"
            )
        return
    if not any(c.id == child_id for c in settings.children):
        raise UnknownChildError(child_id)


def _debit_transaction_child_id(owner_child_id: str) -> str:
    """The real child_id a CoinTransaction is recorded under for this owner.

    A common-bucket redemption still needs a concrete child_id on the ledger
    row (CoinTransaction.child_id is NOT NULL) — any pooled child's id works
    identically, since get_common_balance() sums across all of them together.
    """
    if owner_child_id != COMMON_BUCKET_ID:
        return owner_child_id
    pooled = pooled_child_ids()
    if not pooled:
        raise ValueError("No shared coin pool is configured")
    return pooled[0]


def _next_position(db: Session, child_id: str) -> int:
    last = (
        db.query(Reward)
        .filter(Reward.child_id == child_id)
        .order_by(Reward.position.desc())
        .first()
    )
    return (last.position + 1) if last else 0


def create_reward(db: Session, child_id: str, title: str, coin_cost: int) -> Reward:
    _validate_owner(child_id)
    if not title.strip():
        raise ValueError("Reward title is required")
    if coin_cost <= 0:
        raise ValueError("Reward coin cost must be positive")

    reward = Reward(
        child_id=child_id, title=title.strip(), coin_cost=coin_cost,
        position=_next_position(db, child_id),
    )
    db.add(reward)
    db.commit()
    db.refresh(reward)
    return reward


def list_rewards(db: Session, child_id: str) -> list[Reward]:
    """Every reward for this owner, in display order. Redeemed rewards stay in
    place (rendered greyed out) rather than being filtered out — a parent can
    always see and undo them."""
    return (
        db.query(Reward)
        .filter(Reward.child_id == child_id)
        .order_by(Reward.position)
        .all()
    )


def update_reward(
    db: Session, reward_id: int, title: str | None, coin_cost: int | None
) -> Reward:
    """A parent can retune title/cost at any time, redeemed or not — the catalog
    is theirs to maintain, independent of redemption history."""
    reward = db.query(Reward).filter(Reward.id == reward_id).first()
    if reward is None:
        raise RewardNotFoundError(reward_id)

    if title is not None:
        if not title.strip():
            raise ValueError("Reward title is required")
        reward.title = title.strip()
    if coin_cost is not None:
        if coin_cost <= 0:
            raise ValueError("Reward coin cost must be positive")
        reward.coin_cost = coin_cost

    db.commit()
    db.refresh(reward)
    return reward


def delete_reward(db: Session, reward_id: int) -> None:
    """Redeemed rewards can't be deleted — that would silently erase the fact
    that coins were spent on it, with no way to undo. Undo the redemption
    first if it truly needs to go."""
    reward = db.query(Reward).filter(Reward.id == reward_id).first()
    if reward is None:
        raise RewardNotFoundError(reward_id)
    if reward.redeemed_at is not None:
        raise RewardAlreadyRedeemedError(reward_id)

    db.delete(reward)
    db.commit()


def move_reward(db: Session, reward_id: int, direction: str) -> list[Reward]:
    """Swap this reward's position with its immediate neighbor. A no-op at
    either end of the list. Returns the owner's full list in its new order."""
    reward = db.query(Reward).filter(Reward.id == reward_id).first()
    if reward is None:
        raise RewardNotFoundError(reward_id)

    rewards = list_rewards(db, reward.child_id)
    idx = next(i for i, r in enumerate(rewards) if r.id == reward_id)
    swap_idx = idx - 1 if direction == "up" else idx + 1
    if 0 <= swap_idx < len(rewards):
        rewards[idx].position, rewards[swap_idx].position = (
            rewards[swap_idx].position,
            rewards[idx].position,
        )
        db.commit()
        rewards = list_rewards(db, reward.child_id)
    return rewards


def redeem_reward(db: Session, reward_id: int) -> Reward:
    """A parent spends the owner's coins on this reward — debits the ledger and
    greys the row out, but never removes it (so it can be undone)."""
    reward = db.query(Reward).filter(Reward.id == reward_id).first()
    if reward is None:
        raise RewardNotFoundError(reward_id)
    if reward.redeemed_at is not None:
        raise RewardAlreadyRedeemedError(reward_id)

    debit_child_id = _debit_transaction_child_id(reward.child_id)
    now = datetime.now(UTC)
    reward.redeemed_at = now
    db.add(CoinTransaction(
        child_id=debit_child_id, task_occurrence_id=None,
        amount=-reward.coin_cost, reason="reward_redeemed",
    ))
    # The title and price as they are today, kept for the stats (ADR-0064): the reward's own
    # row can be renamed or re-priced later.
    db.add(RewardPurchase(
        reward_id=reward.id, owner_id=reward.child_id, child_id=debit_child_id,
        title=reward.title, coin_cost=reward.coin_cost, purchased_at=now.replace(tzinfo=None),
    ))
    db.commit()
    db.refresh(reward)
    return reward


def undo_redeem_reward(db: Session, reward_id: int) -> Reward:
    """Reverses a mistaken redemption — refunds the coins and un-greys the
    reward, restoring it to its original spot in the list."""
    reward = db.query(Reward).filter(Reward.id == reward_id).first()
    if reward is None:
        raise RewardNotFoundError(reward_id)
    if reward.redeemed_at is None:
        raise RewardNotRedeemedError(reward_id)

    debit_child_id = _debit_transaction_child_id(reward.child_id)
    reward.redeemed_at = None
    db.add(CoinTransaction(
        child_id=debit_child_id, task_occurrence_id=None,
        amount=reward.coin_cost, reason="reward_redeemed_undo",
    ))
    # A purchase made before ADR-0064 has no record: nothing to mark then.
    purchase = (
        db.query(RewardPurchase)
        .filter(RewardPurchase.reward_id == reward.id, RewardPurchase.undone_at.is_(None))
        .order_by(RewardPurchase.id.desc())
        .first()
    )
    if purchase is not None:
        purchase.undone_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    db.refresh(reward)
    return reward
