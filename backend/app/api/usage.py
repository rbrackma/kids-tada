"""Admin's 📊 Écran stats (ADR-0088): a child's time per app, day and hour. For a parent only: neither
address is open without Admin's code."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services import usage

router = APIRouter(tags=["screen-time"])


@router.get("/children/{child_id}/usage")
def get_usage(
    child_id: str,
    period: str = Query("week", description="day, week or month"),
    day: date | None = Query(None, alias="date", description="Any day inside the period; today by default"),  # noqa: B008 - FastAPI idiom
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    try:
        return usage.summary(db, child_id, period, day)
    except LookupError:
        raise HTTPException(status_code=404, detail="Unknown child") from None
    except ValueError:
        raise HTTPException(status_code=422, detail=f"period must be one of {', '.join(usage.PERIODS)}") from None


@router.delete("/children/{child_id}/usage")
def delete_usage(child_id: str, db: Session = Depends(get_db)) -> dict[str, int]:  # noqa: B008 - FastAPI DI idiom
    if child_id not in {c.id for c in settings.children}:
        raise HTTPException(status_code=404, detail="Unknown child")
    return {"deleted": usage.empty(db, child_id)}
