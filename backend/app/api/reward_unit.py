"""Admin-configurable reward-unit icon (coin/star/heart, ADR-0036) — purely
cosmetic, so it lives here as its own tiny settings resource rather than
folded into any coin/reward endpoint. The kiosk and Admin also pick it up
for free from GET /config, since both already fetch that once at startup.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.reward_unit import (
    InvalidRewardUnitError,
    get_reward_unit,
    update_reward_unit,
)

router = APIRouter(tags=["reward-unit"])


class RewardUnitOut(BaseModel):
    unit: str


class RewardUnitIn(BaseModel):
    unit: str


@router.get("/admin/reward-unit", response_model=RewardUnitOut)
def read_reward_unit(
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> RewardUnitOut:
    return RewardUnitOut(unit=get_reward_unit(db))


@router.put("/admin/reward-unit", response_model=RewardUnitOut)
def write_reward_unit(
    payload: RewardUnitIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> RewardUnitOut:
    try:
        unit = update_reward_unit(db, payload.unit)
    except InvalidRewardUnitError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return RewardUnitOut(unit=unit)
