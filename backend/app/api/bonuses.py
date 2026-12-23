from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import CoinBonus
from app.schemas import BonusOut, ClaimBonusResponse, CreateBonusRequest
from app.services.bonuses import (
    BonusAlreadyRevokedError,
    BonusNotFoundError,
    BonusNotOwnedError,
    BonusUnavailableError,
    claim_bonus,
    count_bonus_history,
    create_bonus,
    delete_bonus_from_history,
    delete_bonus_history,
    list_bonuses,
    list_bonuses_for_child,
    revoke_bonus,
)
from app.services.history import TOTAL_HEADER
from app.services.tasks import UnknownChildError

router = APIRouter(tags=["bonuses"])


def _to_out(b: CoinBonus) -> BonusOut:
    return BonusOut(
        id=b.id, child_id=b.child_id, amount=b.amount, time_band=b.time_band, message=b.message,
        claimed=b.claimed_at is not None, revoked=b.revoked_at is not None,
        created_at=b.created_at.isoformat(),
    )


@router.post("/children/{child_id}/bonuses", response_model=BonusOut)
def admin_create_bonus(
    child_id: str, body: CreateBonusRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> BonusOut:
    try:
        bonus = create_bonus(db, child_id, body.amount, body.time_band, body.message)
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_out(bonus)


@router.get("/bonuses", response_model=list[BonusOut])
def admin_list_bonuses(
    response: Response,
    scope: Literal["current", "history"] | None = None,
    limit: int | None = Query(default=None, ge=1, le=500),
    before_id: int | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[BonusOut]:
    """Admin's list (ADR-0053): `scope=current` is today's bonuses, `scope=history` older ones,
    paged with `limit` / `before_id`. No parameters: everything, as before."""
    if scope == "history":
        response.headers[TOTAL_HEADER] = str(count_bonus_history(db))
    return [_to_out(b) for b in list_bonuses(db, scope, limit, before_id)]


@router.delete("/bonuses/history")
def admin_delete_bonus_history(db: Session = Depends(get_db)) -> dict[str, int]:  # noqa: B008 - FastAPI DI idiom
    """Empties Admin's history: everything the folded list shows (ADR-0067)."""
    return {"deleted": delete_bonus_history(db)}


@router.delete("/bonuses/{entry_id}", status_code=204)
def admin_delete_bonus(entry_id: int, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    """One entry off Admin's lists; coins already given stay, one still waiting is taken back (ADR-0067)."""
    try:
        delete_bonus_from_history(db, entry_id)
    except BonusNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown entry")


@router.post("/bonuses/{bonus_id}/revoke", response_model=BonusOut)
def admin_revoke_bonus(bonus_id: int, db: Session = Depends(get_db)) -> BonusOut:  # noqa: B008 - FastAPI DI idiom
    try:
        bonus = revoke_bonus(db, bonus_id)
    except BonusNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown bonus")
    except BonusAlreadyRevokedError:
        raise HTTPException(status_code=409, detail="Already revoked")
    return _to_out(bonus)


@router.get("/children/{child_id}/bonuses", response_model=list[BonusOut])
def list_child_bonuses(child_id: str, db: Session = Depends(get_db)) -> list[BonusOut]:  # noqa: B008 - FastAPI DI idiom
    return [_to_out(b) for b in list_bonuses_for_child(db, child_id)]


@router.post("/children/{child_id}/bonuses/{bonus_id}/claim", response_model=ClaimBonusResponse)
def claim(
    child_id: str, bonus_id: int, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> ClaimBonusResponse:
    try:
        coins_awarded, balance, coins_gained_today, coins_lost_today = claim_bonus(
            db, child_id, bonus_id
        )
    except BonusNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown bonus")
    except BonusNotOwnedError:
        raise HTTPException(status_code=403, detail="This bonus is not assigned to this child")
    except BonusUnavailableError:
        raise HTTPException(status_code=409, detail="Already claimed or revoked")
    return ClaimBonusResponse(
        coins_awarded=coins_awarded, balance=balance,
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )
