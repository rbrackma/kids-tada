"""« ＋ Temps en plus » in Admin's « Temps d'écran aujourd'hui »: a parent gives a child more time
today in Steam or on Windows, with one tap (ADR-0077). Family Link has its own route
(app/api/familylink.py), because its bonus time is per device.

It is the module's /grant, the same call a finished list makes, so the time adds up with rewards
and ends by itself. Admin only: the kiosk never calls it.
"""

from __future__ import annotations

from typing import Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.provider_control import writes_allowed
from app.core.config import settings
from app.core.error_codes import coded, passed_on
from app.db.session import get_db
from app.services import screen_time

router = APIRouter(tags=["screen-time"])

TIMEOUT_SECONDS = 25.0  # Family Safety: several calls to Microsoft, read back until it shows


class ExtraTimeIn(BaseModel):
    minutes: int = Field(ge=1, le=720)
    # The parent has read that today's hours are over (or the PC is locked) and wants it anyway.
    outside_hours: bool = False


class ExtraTimeOut(BaseModel):
    given: bool
    # Not given: why a parent must say yes first (screen_time.HOLD_CODES).
    reason: str | None = None


@router.post("/children/{child_id}/extra-time/{provider_id}", response_model=ExtraTimeOut)
def give_extra_time(
    child_id: str,
    provider_id: Literal["steam", "family_safety"],
    payload: ExtraTimeIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> ExtraTimeOut:
    provider = screen_time.INCENTIVE_PROVIDERS[provider_id]
    url = getattr(settings, provider.url_setting, "")
    if not url:
        raise HTTPException(status_code=404, detail=f"{provider.label} module is not configured", headers=coded("module_off"))
    writes_allowed(provider_id)(db)
    try:
        response = httpx.post(
            f"{url.rstrip('/')}/grant",
            json={
                "reward_id": f"admin-extra-{uuid4().hex}",  # each press is a grant of its own
                "child": child_id,
                "minutes": payload.minutes,
                "allow_outside_hours": payload.outside_hours,
            },
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail=f"Could not reach the {provider.label} module", headers=coded("module_silent"),
        ) from exc
    reason = screen_time.hold_code(response)
    if reason:
        return ExtraTimeOut(given=False, reason=reason)
    if response.is_error:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        raise HTTPException(
            status_code=422 if response.status_code == 422 else 502,
            detail=detail or f"{provider.label} module answered HTTP {response.status_code}",
            headers=passed_on(response),
        )
    return ExtraTimeOut(given=True)
