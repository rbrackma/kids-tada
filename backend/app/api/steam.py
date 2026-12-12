"""Admin's window on Steam playtime (ADR-0048 follow-up) -- a thin proxy to the optional
kids-tada-steam module, so a parent can manage a child's Steam playtime limits (allowed
hours, time limit per day, today's extra time) from Admin instead of the Steam app.

Admin only: the kiosk never calls these, so a child can't change their own limits. (Like
the rest of Admin, they rely on the home network, ADR-0043 -- there is no login.)

404 when the module isn't configured (STEAM_PROVIDER_URL empty), 502 when it can't be
reached; the module's own 422/502 (bad input, Steam refused) are passed through with
their message.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Body, HTTPException

from app.core.config import settings

router = APIRouter(tags=["steam"])

TIMEOUT_SECONDS = 15.0  # a write is read, write, read back -- three Steam calls


def _call(method: str, path: str, json: Any = None) -> Any:
    url = settings.steam_provider_url
    if not url:
        raise HTTPException(status_code=404, detail="Steam module is not configured (STEAM_PROVIDER_URL)")
    try:
        response = httpx.request(method, f"{url.rstrip('/')}{path}", json=json, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not reach the Steam module") from exc
    if response.status_code in (404, 422, 502):
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise HTTPException(status_code=response.status_code, detail=detail)
    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Steam module answered HTTP {response.status_code}")
    return response.json()


@router.get("/steam/status")
def steam_status() -> dict:
    """Signed in or not, until when, and which kiosk children have Steam."""
    return _call("GET", "/admin/status")


@router.get("/children/{child_id}/steam/schedule")
def get_schedule(child_id: str) -> dict:
    return _call("GET", f"/people/{child_id}/schedule")


@router.put("/children/{child_id}/steam/schedule")
def put_schedule(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/schedule", body)


@router.put("/children/{child_id}/steam/today")
def put_today(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/today", body)
