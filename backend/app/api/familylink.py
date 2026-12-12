"""Admin's window on Family Link's weekly schedule -- a thin proxy to the optional
kids-tada-familylink module, like app/api/steam.py for Steam: the daily limit for each
weekday (editable) and the bedtime hours (shown), with the last-known schedule when Google
can't be reached. Admin only: the kiosk never calls these.

404 when the module isn't configured (FAMILYLINK_PROVIDER_URL empty), 502 when it can't
be reached; the module's own 422/502 are passed through with their message.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Body, HTTPException

from app.core.config import settings

router = APIRouter(tags=["familylink"])

# A write is read, write per changed day, then re-reads 0 / 3 / 5 s later (Google applies
# writes a moment late and answers 200 even for one that did nothing).
TIMEOUT_SECONDS = 30.0


def _call(method: str, path: str, json: Any = None) -> Any:
    url = settings.familylink_provider_url
    if not url:
        raise HTTPException(status_code=404, detail="Family Link module is not configured (FAMILYLINK_PROVIDER_URL)")
    try:
        response = httpx.request(method, f"{url.rstrip('/')}{path}", json=json, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not reach the Family Link module") from exc
    if response.status_code in (404, 422, 502):
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise HTTPException(status_code=response.status_code, detail=detail)
    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Family Link module answered HTTP {response.status_code}")
    return response.json()


@router.get("/familylink/status")
def familylink_status() -> dict:
    """Which kiosk children have Family Link, and whether the cookie works."""
    return _call("GET", "/admin/status")


@router.get("/children/{child_id}/familylink/schedule")
def get_schedule(child_id: str) -> dict:
    return _call("GET", f"/people/{child_id}/schedule")


@router.put("/children/{child_id}/familylink/schedule")
def put_schedule(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/schedule", body)
