"""Manual coin bonuses — an admin grants extra coins that a child taps to claim.

Unlike task completion, a bonus doesn't come from Google Tasks at all; it's
created directly by a parent (e.g. "Child 1 was extra helpful this morning").
The child still has to tap it to actually receive the coins — the same
tap-to-confirm interaction as a normal task — and a parent can revoke a
mistaken bonus at any point, before or after it's been claimed.
"""
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinBonus, CoinTransaction
from app.services import history
from app.services.coins import get_balance, get_todays_earned, start_of_today_utc_naive
from app.services.tasks import UnknownChildError


class BonusNotFoundError(Exception):
    """No CoinBonus row matches this id."""


class BonusNotOwnedError(Exception):
    """This bonus belongs to a different child (ADR-0008-style ownership check)."""


class BonusUnavailableError(Exception):
    """Already claimed, or already revoked — can't be claimed (again)."""


class BonusAlreadyRevokedError(Exception):
    """Revoke called twice on the same bonus."""


def create_bonus(
    db: Session, child_id: str, amount: int, time_band: str, message: str | None = None
) -> CoinBonus:
    if not any(c.id == child_id for c in settings.children):
        raise UnknownChildError(child_id)
    if amount <= 0:
        raise ValueError("Bonus amount must be positive")

    bonus = CoinBonus(child_id=child_id, amount=amount, time_band=time_band, message=message or None)
    db.add(bonus)
    db.commit()
    db.refresh(bonus)
    return bonus


def list_bonuses(
    db: Session, scope: str | None = None, limit: int | None = None, before_id: int | None = None,
) -> list[CoinBonus]:
    """Newest first, revoked included — the admin view. `scope` "current" (given today) or
    "history" (before today); None, every bonus ever. `limit` / `before_id` page (ADR-0053)."""
    query = db.query(CoinBonus).filter(history.not_hidden(history.BONUS, CoinBonus.id))
    if scope == "current":
        query = query.filter(CoinBonus.created_at >= start_of_today_utc_naive())
    elif scope == "history":
        query = query.filter(CoinBonus.created_at < start_of_today_utc_naive())
    if before_id is not None:
        query = query.filter(CoinBonus.id < before_id)
    if limit:
        return query.order_by(CoinBonus.id.desc()).limit(limit).all()
    return query.order_by(CoinBonus.created_at.desc()).all()


def count_bonus_history(db: Session) -> int:
    return db.query(CoinBonus).filter(
        history.not_hidden(history.BONUS, CoinBonus.id), CoinBonus.created_at < start_of_today_utc_naive()
    ).count()


def delete_bonus_from_history(db: Session, bonus_id: int) -> None:
    """Off Admin's list for good. The coins it gave, and its place in Stats, stay (ADR-0067).
    One the child can still tap is taken back first."""
    bonus = db.get(CoinBonus, bonus_id)
    if bonus is None:
        raise BonusNotFoundError(bonus_id)
    waiting = bonus.claimed_at is None and bonus.revoked_at is None
    if waiting and bonus.created_at >= start_of_today_utc_naive():
        revoke_bonus(db, bonus_id)
    history.hide(db, history.BONUS, [bonus_id])
    db.commit()


def delete_bonus_history(db: Session) -> int:
    """Everything given before today."""
    deleted = history.hide(db, history.BONUS, [b.id for b in list_bonuses(db, "history")])
    db.commit()
    return deleted


def list_bonuses_for_child(db: Session, child_id: str) -> list[CoinBonus]:
    """Today's bonuses for one child, including revoked — the kiosk view.

    A revoked bonus stays visible (rather than silently vanishing) so a child
    who already saw or claimed it can see it was cancelled and doesn't count —
    the frontend renders it in a clearly "cancelled" style, distinct from both
    the pending and claimed states. Scoped to the household's current day
    (like task occurrences) so a bonus doesn't linger on the kiosk screen
    forever once the day it was granted for has passed; the admin's full
    history (list_bonuses) is unaffected.
    """
    return (
        db.query(CoinBonus)
        .filter(
            CoinBonus.child_id == child_id,
            CoinBonus.created_at >= start_of_today_utc_naive(),
        )
        .order_by(CoinBonus.created_at)
        .all()
    )


def claim_bonus(db: Session, child_id: str, bonus_id: int) -> tuple[int, int, int, int]:
    """Child taps to claim a bonus. Returns (coins_awarded, new_balance,
    coins_gained_today, coins_lost_today)."""
    bonus = db.query(CoinBonus).filter(CoinBonus.id == bonus_id).first()
    if bonus is None:
        raise BonusNotFoundError(bonus_id)
    if bonus.child_id != child_id:
        raise BonusNotOwnedError(bonus_id)
    if bonus.revoked_at is not None:
        raise BonusUnavailableError(bonus_id)

    # Atomic claim: only succeeds if still pending at the moment of the UPDATE,
    # so two simultaneous taps can't both award coins (same idea as ADR-0005).
    claimed = (
        db.query(CoinBonus)
        .filter(
            CoinBonus.id == bonus_id,
            CoinBonus.claimed_at.is_(None),
            CoinBonus.revoked_at.is_(None),
        )
        .update({"claimed_at": datetime.now(UTC)}, synchronize_session=False)
    )
    if claimed == 0:
        raise BonusUnavailableError(bonus_id)

    db.add(CoinTransaction(
        child_id=child_id, task_occurrence_id=None, amount=bonus.amount, reason="bonus",
    ))
    db.commit()
    return bonus.amount, get_balance(db, child_id), *get_todays_earned(db, child_id)


def revoke_bonus(db: Session, bonus_id: int) -> CoinBonus:
    """Cancel a bonus — reverses its coin award if it was already claimed."""
    bonus = db.query(CoinBonus).filter(CoinBonus.id == bonus_id).first()
    if bonus is None:
        raise BonusNotFoundError(bonus_id)
    if bonus.revoked_at is not None:
        raise BonusAlreadyRevokedError(bonus_id)

    was_claimed = bonus.claimed_at is not None
    bonus.revoked_at = datetime.now(UTC)
    if was_claimed:
        # Append-only ledger: reverse with a new row, never touch the original (ADR-0005 style).
        db.add(CoinTransaction(
            child_id=bonus.child_id, task_occurrence_id=None,
            amount=-bonus.amount, reason="bonus_revoked",
        ))
    db.commit()
    db.refresh(bonus)
    return bonus
