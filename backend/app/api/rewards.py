from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import Reward
from app.schemas import CreateRewardRequest, MoveRewardRequest, RewardOut, UpdateRewardRequest
from app.services.coins import get_balance, get_common_balance
from app.services.history import TOTAL_HEADER
from app.services.rewards import (
    COMMON_BUCKET_ID,
    RewardAlreadyRedeemedError,
    RewardNotFoundError,
    RewardNotRedeemedError,
    count_reward_history,
    create_reward,
    delete_reward,
    delete_reward_history,
    list_reward_history,
    list_rewards,
    move_reward,
    redeem_reward,
    undo_redeem_reward,
    update_reward,
)
from app.services.screens import Seen, seen
from app.services.tasks import UnknownChildError

router = APIRouter(tags=["rewards"])


def _owner_balance(db: Session, child_id: str) -> int:
    if child_id == COMMON_BUCKET_ID:
        return get_common_balance(db)
    return get_balance(db, child_id)


def _to_out(r: Reward, balance: int) -> RewardOut:
    return RewardOut(
        id=r.id, child_id=r.child_id, title=r.title, coin_cost=r.coin_cost,
        position=r.position, redeemed=r.redeemed_at is not None,
        affordable=balance >= r.coin_cost, created_at=r.created_at.isoformat(),
        redeemed_at=r.redeemed_at.isoformat() if r.redeemed_at else None,
    )


@router.get("/children/{child_id}/rewards", response_model=list[RewardOut])
def list_child_rewards(
    child_id: str, scope: Literal["current"] | None = None, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> list[RewardOut]:
    """`scope=current` leaves out the ones used before today (ADR-0053)."""
    balance = _owner_balance(db, child_id)
    return [_to_out(r, balance) for r in list_rewards(db, child_id, scope)]


@router.post("/children/{child_id}/rewards", response_model=RewardOut)
def admin_create_child_reward(
    child_id: str, body: CreateRewardRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> RewardOut:
    try:
        reward = create_reward(db, child_id, body.title, body.coin_cost)
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_out(reward, _owner_balance(db, child_id))


@router.get("/rewards/common", response_model=list[RewardOut])
def list_common_rewards(
    scope: Literal["current"] | None = None, db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    here: Seen = Depends(seen),  # noqa: B008
) -> list[RewardOut]:
    # Of no use to a child whose coins aren't in the pot.
    if here.own and not any(c.coin_pool and c.id in here for c in settings.children):
        return []
    balance = get_common_balance(db)
    return [_to_out(r, balance) for r in list_rewards(db, COMMON_BUCKET_ID, scope)]


@router.post("/rewards/common", response_model=RewardOut)
def admin_create_common_reward(body: CreateRewardRequest, db: Session = Depends(get_db)) -> RewardOut:  # noqa: B008 - FastAPI DI idiom
    try:
        reward = create_reward(db, COMMON_BUCKET_ID, body.title, body.coin_cost)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_out(reward, get_common_balance(db))


@router.get("/rewards/history", response_model=list[RewardOut])
def admin_reward_history(
    response: Response,
    owner_id: str,
    limit: int | None = Query(default=None, ge=1, le=500),
    before_id: int | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[RewardOut]:
    """What a child, or the family pot (`common`), used before today, last used first (ADR-0053)."""
    response.headers[TOTAL_HEADER] = str(count_reward_history(db, owner_id))
    balance = _owner_balance(db, owner_id)
    return [_to_out(r, balance) for r in list_reward_history(db, owner_id, limit, before_id)]


@router.delete("/rewards/history")
def admin_delete_reward_history(owner_id: str, db: Session = Depends(get_db)) -> dict[str, int]:  # noqa: B008 - FastAPI DI idiom
    """Empties that history; coins and stats stay as they are (ADR-0067)."""
    return {"deleted": delete_reward_history(db, owner_id)}


@router.patch("/rewards/{reward_id}", response_model=RewardOut)
def admin_update_reward(
    reward_id: int, body: UpdateRewardRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> RewardOut:
    try:
        reward = update_reward(db, reward_id, body.title, body.coin_cost)
    except RewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_out(reward, _owner_balance(db, reward.child_id))


@router.delete("/rewards/{reward_id}", status_code=204)
def admin_delete_reward(reward_id: int, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    try:
        delete_reward(db, reward_id)
    except RewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")


@router.post("/rewards/{reward_id}/move", response_model=list[RewardOut])
def admin_move_reward(
    reward_id: int, body: MoveRewardRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> list[RewardOut]:
    try:
        rewards = move_reward(db, reward_id, body.direction)
    except RewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")
    balance = _owner_balance(db, rewards[0].child_id) if rewards else 0
    return [_to_out(r, balance) for r in rewards]


@router.post("/rewards/{reward_id}/redeem", response_model=RewardOut)
def admin_redeem_reward(reward_id: int, db: Session = Depends(get_db)) -> RewardOut:  # noqa: B008 - FastAPI DI idiom
    try:
        reward = redeem_reward(db, reward_id)
    except RewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")
    except RewardAlreadyRedeemedError:
        raise HTTPException(status_code=409, detail="Already redeemed")
    return _to_out(reward, _owner_balance(db, reward.child_id))


@router.post("/rewards/{reward_id}/undo-redeem", response_model=RewardOut)
def admin_undo_redeem_reward(reward_id: int, db: Session = Depends(get_db)) -> RewardOut:  # noqa: B008 - FastAPI DI idiom
    try:
        reward = undo_redeem_reward(db, reward_id)
    except RewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")
    except RewardNotRedeemedError:
        raise HTTPException(status_code=409, detail="Not redeemed")
    return _to_out(reward, _owner_balance(db, reward.child_id))
