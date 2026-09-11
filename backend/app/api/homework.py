"""Kiosk-facing homework endpoints (ADR-0023).

These sit in front of the homework provider module so the kiosk only ever
talks to its own backend — the module's URL is not something a browser on the
LAN should need to know, and coins are awarded here, where the ledger lives.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.homework import (
    AlreadyCompletedError,
    HomeworkNotFoundError,
    ProviderUnavailableError,
    complete_homework,
    get_homework,
    provider_covers_child,
    provider_enabled,
)

router = APIRouter(tags=["homework"])


class HomeworkItemOut(BaseModel):
    id: str
    subject: str
    color: str
    description: str
    due_date: date
    done: bool
    ahead: bool
    coin_value: int


class HomeworkOut(BaseModel):
    # False when no provider is configured at all — the kiosk hides the whole
    # homework surface rather than showing an empty one.
    enabled: bool
    # False when a provider is configured but unreachable; the kiosk keeps
    # showing its cached copy with a staleness badge instead of a hard error.
    available: bool
    items: list[HomeworkItemOut]
    revealed_extra_days: int
    max_extra_days: int
    ahead_bonus_coins: int
    available_beyond: int


class CompleteHomeworkResponse(BaseModel):
    coins_awarded: int
    balance: int
    coins_today: int


def _unknown_child(child_id: str) -> bool:
    return all(c.id != child_id for c in settings.children)


@router.get("/children/{child_id}/homework", response_model=HomeworkOut)
def list_homework(
    child_id: str,
    extra_days: int | None = Query(default=None, ge=0, le=60),
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> HomeworkOut:
    if _unknown_child(child_id):
        raise HTTPException(status_code=404, detail="Unknown child")

    if not provider_enabled():
        return HomeworkOut(
            enabled=False,
            available=False,
            items=[],
            revealed_extra_days=0,
            max_extra_days=settings.homework_max_extra_days,
            ahead_bonus_coins=settings.homework_ahead_bonus_coins,
            available_beyond=0,
        )

    try:
        if not provider_covers_child(child_id):
            return HomeworkOut(
                enabled=False,
                available=False,
                items=[],
                revealed_extra_days=0,
                max_extra_days=settings.homework_max_extra_days,
                ahead_bonus_coins=settings.homework_ahead_bonus_coins,
                available_beyond=0,
            )
        view = get_homework(db, child_id, extra_days)
    except ProviderUnavailableError:
        # Deliberately not a 5xx: the kiosk polls this every minute and an
        # unreachable module is an expected, recoverable state, not a failure
        # the child should be shown.
        return HomeworkOut(
            enabled=True,
            available=False,
            items=[],
            revealed_extra_days=0,
            max_extra_days=settings.homework_max_extra_days,
            ahead_bonus_coins=settings.homework_ahead_bonus_coins,
            available_beyond=0,
        )

    return HomeworkOut(
        enabled=True,
        available=True,
        items=[HomeworkItemOut(**vars(i)) for i in view.items],
        revealed_extra_days=view.revealed_extra_days,
        max_extra_days=view.max_extra_days,
        ahead_bonus_coins=view.ahead_bonus_coins,
        available_beyond=view.available_beyond,
    )


@router.post(
    "/children/{child_id}/homework/{homework_id}/complete",
    response_model=CompleteHomeworkResponse,
)
def complete(
    child_id: str,
    homework_id: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> CompleteHomeworkResponse:
    if _unknown_child(child_id):
        raise HTTPException(status_code=404, detail="Unknown child")
    if not provider_enabled():
        raise HTTPException(status_code=404, detail="Homework is not configured")

    try:
        coins_awarded, balance, coins_today = complete_homework(db, child_id, homework_id)
    except HomeworkNotFoundError:
        raise HTTPException(status_code=403, detail="Homework is not assigned to this child")
    except AlreadyCompletedError:
        raise HTTPException(status_code=409, detail="Already completed")
    except ProviderUnavailableError:
        # 503 so the kiosk's existing retry-then-warn path treats it as
        # transient — the tick genuinely did not land, and re-tapping is right.
        raise HTTPException(status_code=503, detail="Homework module unavailable")

    return CompleteHomeworkResponse(
        coins_awarded=coins_awarded, balance=balance, coins_today=coins_today
    )
