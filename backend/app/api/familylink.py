"""Admin's window on Family Link's weekly schedule -- a thin proxy to the optional
kids-tada-familylink module, like app/api/steam.py for Steam: the daily limit for each
weekday (editable) and the bedtime hours (shown), with the last-known schedule when Google
can't be reached. Admin only: the kiosk never calls these.

404 when the module isn't switched on (COMPOSE_PROFILES), 502 when it can't
be reached; the module's own 422/502 are passed through with their message.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.provider_control import writes_allowed
from app.core.config import settings
from app.core.error_codes import coded, passed_on

router = APIRouter(tags=["familylink"])

MANAGED = [Depends(writes_allowed("family_link"))]  # for every route that changes something there

# A write is read, write per changed day, then re-reads 0 / 3 / 5 s later (Google applies
# writes a moment late and answers 200 even for one that did nothing).
TIMEOUT_SECONDS = 30.0
# The same hours and limit for the whole week (ADR-0082) is up to 14 writes, one after the other.
WEEK_TIMEOUT_SECONDS = 90.0


def _call(method: str, path: str, json: Any = None, timeout: float = TIMEOUT_SECONDS) -> Any:
    url = settings.familylink_provider_url
    if not url:
        raise HTTPException(status_code=404, detail="The Family Link module is not switched on", headers=coded("module_off"))
    try:
        response = httpx.request(method, f"{url.rstrip('/')}{path}", json=json, timeout=timeout)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail="Could not reach the Family Link module", headers=coded("module_silent"),
        ) from exc
    if response.status_code in (404, 422, 502):
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise HTTPException(status_code=response.status_code, detail=detail, headers=passed_on(response))
    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Family Link module answered HTTP {response.status_code}")
    return response.json()


@router.get("/familylink/status")
def familylink_status() -> dict:
    """Which kiosk children have Family Link, and whether the cookie works."""
    return _call("GET", "/admin/status")


@router.get("/familylink/sessions")
def familylink_sessions() -> dict:
    """The module's session journal (ADR-0052): how long each pasted Google session lived,
    and the events just before it ended. Names of cookies only, never values."""
    return _call("GET", "/admin/sessions")


@router.delete("/familylink/sessions/history")
def delete_familylink_sessions() -> dict:
    """Empties the journal, except the session in use now (ADR-0067)."""
    return _call("DELETE", "/admin/sessions/history")


@router.delete("/familylink/sessions/{session_id}")
def delete_familylink_session(session_id: int) -> dict:
    return _call("DELETE", f"/admin/sessions/{session_id}")


@router.get("/children/{child_id}/familylink/schedule")
def get_schedule(child_id: str) -> dict:
    return _call("GET", f"/people/{child_id}/schedule")


@router.put("/children/{child_id}/familylink/schedule", dependencies=MANAGED)
def put_schedule(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/schedule", body, timeout=WEEK_TIMEOUT_SECONDS)


@router.get("/children/{child_id}/familylink/apps")
def get_apps(child_id: str) -> dict:
    """The child's apps and their own limits, read when a parent asks (ADR-0082)."""
    return _call("GET", f"/people/{child_id}/apps")


@router.put("/children/{child_id}/familylink/apps", dependencies=MANAGED)
def put_apps(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/apps", body, timeout=WEEK_TIMEOUT_SECONDS)


class BonusIn(BaseModel):
    """Extra screen time for today on one of the child's devices, given from Admin (like
    Steam's "+15 min today"). Any number of minutes, 1 to 12 hours."""

    minutes: int = Field(ge=1, le=720)
    device_id: str = Field(min_length=1)
    # Shown in the module's log; the id above is what Family Link gets.
    device_label: str = ""


@router.post("/children/{child_id}/familylink/bonus", dependencies=MANAGED)
def give_bonus(child_id: str, body: BonusIn) -> dict:
    """Family Link's bonus time, through the module's /grant — the same call a screen-time
    reward makes. Each press is its own grant (a fresh id), so pressing twice gives twice."""
    return _call("POST", "/grant", {
        "reward_id": f"admin-bonus-{uuid4().hex}",
        "child": child_id,
        "device": body.device_label or body.device_id,
        "device_id": body.device_id,
        "minutes": body.minutes,
    })
