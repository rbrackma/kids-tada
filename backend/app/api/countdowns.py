from datetime import UTC

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Countdown
from app.schemas import CountdownActionResponse, CountdownOut, CreateCountdownRequest
from app.services.coins import get_balance, get_todays_earned
from app.services.countdowns import (
    GRACE_SECONDS,
    CountdownAlreadyPenalizedError,
    CountdownAlreadyResolvedError,
    CountdownNotFoundError,
    CountdownNotOwnedError,
    NoPooledChildrenError,
    acknowledge_countdown,
    cancel_countdown,
    enforce_penalty,
    get_active_countdown_for_child,
    list_countdowns,
    penalized_child_id,
    start_countdown,
)
from app.services.tasks import UnknownChildError

router = APIRouter(tags=["countdowns"])


def _to_out(c: Countdown) -> CountdownOut:
    return CountdownOut(
        id=c.id, child_id=c.child_id, pool=c.pool, label=c.label,
        duration_seconds=c.duration_seconds, grace_seconds=GRACE_SECONDS, penalty_coins=c.penalty_coins,
        started_at=c.started_at.replace(tzinfo=UTC).isoformat(),
        acknowledged=c.acknowledged_at is not None,
        penalty_applied=c.penalty_applied_at is not None,
        penalty_source=c.penalty_source,
        cancelled=c.cancelled_at is not None,
        superseded=c.superseded_at is not None,
    )


def _action_response(db: Session, countdown: Countdown) -> CountdownActionResponse:
    child_id = penalized_child_id(countdown)
    coins_gained_today, coins_lost_today = get_todays_earned(db, child_id)
    return CountdownActionResponse(
        countdown=_to_out(countdown), balance=get_balance(db, child_id),
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )


@router.post("/countdowns", response_model=CountdownOut)
def admin_start_countdown(
    body: CreateCountdownRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> CountdownOut:
    try:
        countdown = start_countdown(
            db, child_id=body.child_id, pool=body.pool, label=body.label,
            duration_seconds=body.duration_seconds, penalty_coins=body.penalty_coins,
        )
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    except NoPooledChildrenError:
        raise HTTPException(status_code=400, detail="No child is configured with a shared coin pool")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_out(countdown)


@router.get("/countdowns", response_model=list[CountdownOut])
def admin_list_countdowns(db: Session = Depends(get_db)) -> list[CountdownOut]:  # noqa: B008 - FastAPI DI idiom
    return [_to_out(c) for c in list_countdowns(db)]


@router.post("/countdowns/{countdown_id}/cancel", response_model=CountdownOut)
def admin_cancel_countdown(countdown_id: int, db: Session = Depends(get_db)) -> CountdownOut:  # noqa: B008 - FastAPI DI idiom
    try:
        countdown = cancel_countdown(db, countdown_id)
    except CountdownNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown countdown")
    except CountdownAlreadyResolvedError:
        raise HTTPException(status_code=409, detail="Already resolved")
    return _to_out(countdown)


@router.post("/countdowns/{countdown_id}/enforce", response_model=CountdownActionResponse)
def admin_enforce_countdown(
    countdown_id: int, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> CountdownActionResponse:
    """Apply the coin penalty right now regardless of acknowledgement — the
    parent's override for a tap made in anger/bad faith rather than real
    compliance (see Countdown's model docstring)."""
    try:
        countdown = enforce_penalty(db, countdown_id)
    except CountdownNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown countdown")
    except CountdownAlreadyPenalizedError:
        raise HTTPException(status_code=409, detail="Penalty already applied")
    except CountdownAlreadyResolvedError:
        raise HTTPException(status_code=409, detail="Cancelled or superseded — nothing left to enforce")
    return _action_response(db, countdown)


@router.get("/children/{child_id}/countdown", response_model=CountdownOut | None)
def get_child_countdown(child_id: str, db: Session = Depends(get_db)) -> CountdownOut | None:  # noqa: B008 - FastAPI DI idiom
    try:
        countdown = get_active_countdown_for_child(db, child_id)
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    return _to_out(countdown) if countdown is not None else None


@router.post("/children/{child_id}/countdowns/{countdown_id}/acknowledge", response_model=CountdownActionResponse)
def acknowledge(
    child_id: str, countdown_id: int, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> CountdownActionResponse:
    try:
        countdown = acknowledge_countdown(db, child_id, countdown_id)
    except CountdownNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown countdown")
    except CountdownNotOwnedError:
        raise HTTPException(status_code=403, detail="This countdown does not target this child")
    except CountdownAlreadyResolvedError:
        raise HTTPException(status_code=409, detail="Already resolved")
    return _action_response(db, countdown)
