"""Admin's window on a child's Windows limits (ADR-0066) -- a thin proxy to the optional
kids-tada-familysafety module, like app/api/steam.py for Steam.

Admin only: the kiosk never calls these, so a child can't change their own limits. (Like
the rest of Admin, they rely on the home network, ADR-0043 -- there is no login.)

404 when the module isn't switched on (COMPOSE_PROFILES), 502 when it can't
be reached; the module's own 422/502 are passed through with their message.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException

from app.api.provider_control import writes_allowed
from app.core.config import settings
from app.core.error_codes import coded, passed_on

router = APIRouter(tags=["family-safety"])

MANAGED = [Depends(writes_allowed("family_safety"))]  # for every route that changes something there

TIMEOUT_SECONDS = 25.0  # a save is several calls to Microsoft, read back until it shows


def _call(method: str, path: str, json: Any = None) -> Any:
    url = settings.familysafety_provider_url
    if not url:
        raise HTTPException(status_code=404, detail="The Family Safety module is not switched on", headers=coded("module_off"))
    try:
        response = httpx.request(method, f"{url.rstrip('/')}{path}", json=json, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail="Could not reach the Family Safety module", headers=coded("module_silent"),
        ) from exc
    if response.status_code in (422, 502):
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise HTTPException(status_code=response.status_code, detail=detail, headers=passed_on(response))
    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Family Safety module answered HTTP {response.status_code}")
    return response.json()


@router.get("/familysafety/status")
def familysafety_status() -> dict:
    """Signed in or not, and which kiosk children are linked."""
    return _call("GET", "/admin/status")


@router.get("/children/{child_id}/familysafety/schedule")
def get_schedule(child_id: str) -> dict:
    return _call("GET", f"/people/{child_id}/schedule")


@router.put("/children/{child_id}/familysafety/schedule", dependencies=MANAGED)
def put_schedule(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/schedule", body)


@router.get("/children/{child_id}/familysafety/apps")
def get_apps(child_id: str) -> dict:
    """The child's Windows apps and their limits. Only read for now (ADR-0082)."""
    return _call("GET", f"/people/{child_id}/apps")


@router.put("/children/{child_id}/familysafety/today", dependencies=MANAGED)
def put_today(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/today", body)
