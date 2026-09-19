from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import AdjustCoinsRequest, AdjustCoinsResponse
from app.services.coin_adjustments import adjust_coins
from app.services.tasks import UnknownChildError

router = APIRouter(tags=["coins"])


@router.post("/children/{child_id}/coins/adjust", response_model=AdjustCoinsResponse)
def admin_adjust_coins(
    child_id: str, body: AdjustCoinsRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> AdjustCoinsResponse:
    try:
        amount_applied, balance, coins_gained_today, coins_lost_today = adjust_coins(
            db, child_id, body.amount, body.reason, body.when
        )
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return AdjustCoinsResponse(
        amount_applied=amount_applied, balance=balance,
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )
