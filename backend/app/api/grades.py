"""Kiosk-facing grades endpoints, and the admin settings that filter them (ADR-0028).

Sits in front of the same homework provider module (ADR-0022): the browser on
the LAN never needs the module's own URL, and coins are awarded here, where
the ledger lives. Unlike homework there is nothing to push upstream — a grade
is read-only Pronote data — so there is no undo endpoint either; a mistaken
tap is corrected with the existing manual coin-adjustment tool in Admin.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.grades import (
    GradeNotEligibleError,
    InvalidGradeSettingsError,
    ProviderUnavailableError,
    acknowledge_grade,
    get_grade_settings,
    list_grades,
    provider_covers_child,
    provider_enabled,
    provider_supports_grades,
    update_grade_settings,
    worst_grade,
)

router = APIRouter(tags=["grades"])


class GradeItemOut(BaseModel):
    id: str
    subject: str
    color: str
    grade_value: float
    out_of: float
    date: date
    coin_value: int
    grade_text: str | None = None


class GradesOut(BaseModel):
    # False when no provider is configured at all, or it doesn't cover this
    # child, or it never implemented the capability — the kiosk hides the
    # whole strip rather than showing an empty one.
    enabled: bool
    # False when a provider is configured but unreachable.
    available: bool
    items: list[GradeItemOut]


class AcknowledgeGradeResponse(BaseModel):
    coins_awarded: int
    balance: int
    coins_gained_today: int
    coins_lost_today: int


class GradeSettingsOut(BaseModel):
    scale_max: float  # the best grade
    scale_worst: float
    coin_threshold_min: float
    coin_threshold_max: float


class GradeSettingsIn(BaseModel):
    scale_max: float
    scale_worst: float | None = None  # not sent: unchanged
    coin_threshold_min: float
    coin_threshold_max: float


def _unknown_child(child_id: str) -> bool:
    return all(c.id != child_id for c in settings.children)


def _empty(*, enabled: bool, available: bool) -> GradesOut:
    return GradesOut(enabled=enabled, available=available, items=[])


@router.get("/children/{child_id}/grades", response_model=GradesOut)
def get_child_grades(
    child_id: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> GradesOut:
    if _unknown_child(child_id):
        raise HTTPException(status_code=404, detail="Unknown child")

    if not provider_enabled():
        return _empty(enabled=False, available=False)

    try:
        # A module that covers this child but never implemented the
        # capability is a valid implementation — same result as not covering
        # the child at all: no strip, not an empty one.
        if not provider_covers_child(child_id) or not provider_supports_grades():
            return _empty(enabled=False, available=False)
        items = list_grades(db, child_id)
    except ProviderUnavailableError:
        # Deliberately not a 5xx: the kiosk polls this every minute and an
        # unreachable module is an expected, recoverable state.
        return _empty(enabled=True, available=False)

    return GradesOut(
        enabled=True,
        available=True,
        items=[GradeItemOut(**vars(i)) for i in items],
    )


@router.post("/children/{child_id}/grades/{grade_id}/acknowledge", response_model=AcknowledgeGradeResponse)
def acknowledge(
    child_id: str,
    grade_id: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> AcknowledgeGradeResponse:
    if _unknown_child(child_id):
        raise HTTPException(status_code=404, detail="Unknown child")
    if not provider_enabled():
        raise HTTPException(status_code=404, detail="Grades are not configured")

    try:
        coins_awarded, balance, coins_gained_today, coins_lost_today = acknowledge_grade(
            db, child_id, grade_id
        )
    except GradeNotEligibleError:
        raise HTTPException(status_code=409, detail="Grade is no longer available to acknowledge")
    except ProviderUnavailableError:
        raise HTTPException(status_code=503, detail="Grades module unavailable")

    return AcknowledgeGradeResponse(
        coins_awarded=coins_awarded, balance=balance,
        coins_gained_today=coins_gained_today, coins_lost_today=coins_lost_today,
    )


@router.get("/admin/grade-settings", response_model=GradeSettingsOut)
def read_grade_settings(
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> GradeSettingsOut:
    row = get_grade_settings(db)
    return GradeSettingsOut(
        scale_max=row.scale_max,
        scale_worst=worst_grade(row),
        coin_threshold_min=row.coin_threshold_min,
        coin_threshold_max=row.coin_threshold_max,
    )


@router.put("/admin/grade-settings", response_model=GradeSettingsOut)
def write_grade_settings(
    payload: GradeSettingsIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> GradeSettingsOut:
    try:
        row = update_grade_settings(
            db, payload.scale_max, payload.coin_threshold_min, payload.coin_threshold_max,
            payload.scale_worst,
        )
    except InvalidGradeSettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return GradeSettingsOut(
        scale_max=row.scale_max,
        scale_worst=worst_grade(row),
        coin_threshold_min=row.coin_threshold_min,
        coin_threshold_max=row.coin_threshold_max,
    )
