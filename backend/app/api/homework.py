"""Kiosk-facing homework endpoints (ADR-0023).

These sit in front of the homework provider module so the kiosk only ever
talks to its own backend — the module's URL is not something a browser on the
LAN should need to know, and coins are awarded here, where the ledger lives.
"""

from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.history import TOTAL_HEADER
from app.services.homework import (
    AlreadyCompletedError,
    AlreadyUndoneError,
    HomeworkNotFoundError,
    HomeworkNotOwnedError,
    ProviderUnavailableError,
    complete_homework,
    count_completion_history,
    delete_completion_from_history,
    delete_completion_history,
    get_ahead_bonus,
    get_homework,
    list_completions,
    provider_covers_child,
    provider_enabled,
    provider_location,
    set_ahead_bonus,
    undo_homework,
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
    links: list[str] = []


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
    coins_gained_today: int
    coins_lost_today: int


class UndoHomeworkResponse(BaseModel):
    coins_removed: int
    balance: int
    coins_gained_today: int
    coins_lost_today: int


class HomeworkCompletionOut(BaseModel):
    id: str
    child_id: str
    subject: str
    due_date: date
    coins_awarded: int
    ahead_of_horizon: bool
    completed_at: datetime
    undone_at: datetime | None


def _unknown_child(child_id: str) -> bool:
    return all(c.id != child_id for c in settings.children)


def _as_utc(value: datetime | None) -> datetime | None:
    """Stamp naive UTC timestamps as UTC before they leave the API.

    These columns carry `server_default=func.now()`, which SQLite fills with
    UTC — but naive. Serialized without an offset, a browser parses the string
    as *local* time, so a completion made seconds ago renders as "il y a 2 h"
    in any household that is not on UTC.
    """
    return value if value is None else value.replace(tzinfo=UTC)


def _completion_out(row) -> "HomeworkCompletionOut":
    return HomeworkCompletionOut(
        id=row.id,
        child_id=row.child_id,
        subject=row.subject,
        due_date=row.due_date,
        coins_awarded=row.coins_awarded,
        ahead_of_horizon=row.ahead_of_horizon,
        completed_at=_as_utc(row.completed_at),
        undone_at=_as_utc(row.undone_at),
    )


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
            ahead_bonus_coins=get_ahead_bonus(db),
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
                ahead_bonus_coins=get_ahead_bonus(db),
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
            ahead_bonus_coins=get_ahead_bonus(db),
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
        coins_awarded, balance, coins_gained_today, coins_lost_today = complete_homework(
            db, child_id, homework_id
        )
    except HomeworkNotFoundError:
        raise HTTPException(status_code=403, detail="Homework is not assigned to this child")
    except AlreadyCompletedError:
        raise HTTPException(status_code=409, detail="Already completed")
    except ProviderUnavailableError:
        # 503 so the kiosk's existing retry-then-warn path treats it as
        # transient — the tick genuinely did not land, and re-tapping is right.
        raise HTTPException(status_code=503, detail="Homework module unavailable")

    return CompleteHomeworkResponse(
        coins_awarded=coins_awarded, balance=balance,
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )


class HomeworkProviderOut(BaseModel):
    enabled: bool
    # The module's container and the port it answers on, from the NAS too.
    container: str | None
    port: int | None


@router.get("/homework/provider", response_model=HomeworkProviderOut)
def homework_provider() -> HomeworkProviderOut:
    """Which school module Admin should open (Pronote or Schulmanager, ADR-0055)."""
    location = provider_location()
    return HomeworkProviderOut(
        enabled=provider_enabled(),
        container=location[0] if location else None,
        port=location[1] if location else None,
    )


class HomeworkSettingsBody(BaseModel):
    # 0 = nothing extra for homework done in advance.
    ahead_bonus_coins: int = Field(ge=0, le=20)


@router.get("/homework/settings", response_model=HomeworkSettingsBody)
def read_homework_settings(db: Session = Depends(get_db)) -> HomeworkSettingsBody:  # noqa: B008 - FastAPI DI idiom
    return HomeworkSettingsBody(ahead_bonus_coins=get_ahead_bonus(db))


@router.put("/homework/settings", response_model=HomeworkSettingsBody)
def save_homework_settings(body: HomeworkSettingsBody, db: Session = Depends(get_db)) -> HomeworkSettingsBody:  # noqa: B008 - FastAPI DI idiom
    """Counts from the next homework ticked; coins already given stay as they are."""
    set_ahead_bonus(db, body.ahead_bonus_coins)
    return HomeworkSettingsBody(ahead_bonus_coins=get_ahead_bonus(db))


@router.get("/homework/completions", response_model=list[HomeworkCompletionOut])
def list_homework_completions(
    response: Response,
    limit: int = Query(default=50, ge=1, le=500),
    scope: Literal["current", "history"] | None = None,
    before: datetime | None = None,
    before_id: str | None = None,
    child_id: str | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[HomeworkCompletionOut]:
    """Recent completions, of `child_id` or of all children — the Admin undo list (ADR-0024). `scope=current`
    is today's; `scope=history` the older ones, paged with `before` / `before_id` (ADR-0053)."""
    if scope == "history":
        response.headers[TOTAL_HEADER] = str(count_completion_history(db, child_id))
    if before is not None and before.tzinfo is not None:
        before = before.astimezone(UTC).replace(tzinfo=None)  # stored as naive UTC
    return [_completion_out(row) for row in list_completions(db, limit, scope, before, before_id, child_id)]


@router.delete("/homework/completions/history")
def admin_delete_homework_completion_history(
    child_id: str | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> dict[str, int]:
    """Empties Admin's history: everything the folded list shows (ADR-0067), so only `child_id`'s when given."""
    return {"deleted": delete_completion_history(db, child_id)}


@router.delete("/homework/completions/{entry_id}", status_code=204)
def admin_delete_homework_completion(entry_id: str, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    """One entry off Admin's history; coins and Stats don't change (ADR-0067)."""
    try:
        delete_completion_from_history(db, entry_id)
    except HomeworkNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown entry")


@router.post(
    "/children/{child_id}/homework/{homework_id}/uncomplete",
    response_model=UndoHomeworkResponse,
)
def uncomplete(
    child_id: str,
    homework_id: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> UndoHomeworkResponse:
    if not provider_enabled():
        raise HTTPException(status_code=404, detail="Homework is not configured")

    try:
        coins_removed, balance, coins_gained_today, coins_lost_today = undo_homework(
            db, child_id, homework_id
        )
    except HomeworkNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown homework completion")
    except HomeworkNotOwnedError:
        raise HTTPException(status_code=403, detail="Completion belongs to a different child")
    except AlreadyUndoneError:
        raise HTTPException(status_code=409, detail="Already undone")
    except ProviderUnavailableError:
        raise HTTPException(status_code=503, detail="Homework module unavailable")

    return UndoHomeworkResponse(
        coins_removed=coins_removed, balance=balance,
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )
