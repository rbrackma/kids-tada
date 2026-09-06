"""Debug-only endpoints for local testing — wipe local state, never touch Google Tasks.

Not gated behind any flag today (the admin app has no auth model to hook into —
ADR-0002/local-network assumption); the frontend labels these clearly as debug
tools and requires a confirmation dialog before calling either one.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import CoinTransaction, TaskOccurrence

router = APIRouter(prefix="/debug", tags=["debug"])


@router.post("/reset-tasks")
def reset_tasks(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """Delete every task_occurrence — every task shows as not-yet-completed again.

    Coin transactions are untouched; use /debug/reset-coins separately for those.
    """
    deleted = db.query(TaskOccurrence).delete()
    db.commit()
    return {"deleted": deleted}


@router.post("/reset-coins")
def reset_coins(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """Delete every coin transaction for every child — every balance goes back to 0."""
    deleted = db.query(CoinTransaction).delete()
    db.commit()
    return {"deleted": deleted}
