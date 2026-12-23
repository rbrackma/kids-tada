"""Strict mode, set in Admin (ADR-0010). The kiosk reads it from GET /config."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.confirm_delay import (
    MAX_SECONDS,
    MIN_SECONDS,
    get_confirm_delay,
    set_confirm_delay,
)

router = APIRouter(tags=["confirm-delay"])


class ConfirmDelay(BaseModel):
    enabled: bool
    seconds: int = Field(ge=MIN_SECONDS, le=MAX_SECONDS)


@router.get("/admin/confirm-delay", response_model=ConfirmDelay)
def read_confirm_delay(db: Session = Depends(get_db)) -> ConfirmDelay:  # noqa: B008 - FastAPI DI idiom
    enabled, seconds = get_confirm_delay(db)
    return ConfirmDelay(enabled=enabled, seconds=seconds)


@router.put("/admin/confirm-delay", response_model=ConfirmDelay)
def write_confirm_delay(body: ConfirmDelay, db: Session = Depends(get_db)) -> ConfirmDelay:  # noqa: B008 - FastAPI DI idiom
    set_confirm_delay(db, body.enabled, body.seconds)
    return body
