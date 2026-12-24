"""Admin's window on Steam playtime (ADR-0048 follow-up) -- a thin proxy to the optional
kids-tada-steam module, so a parent can manage a child's Steam playtime limits (allowed
hours, time limit per day, today's extra time) from Admin instead of the Steam app.

Admin only: the kiosk never calls these, so a child can't change their own limits. (Like
the rest of Admin, they rely on the home network, ADR-0043 -- there is no login.)

404 when the module isn't switched on (COMPOSE_PROFILES), 502 when it can't be
reached; the module's own 422/502 (bad input, Steam refused) are passed through with
their message.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException

from app.api.provider_control import writes_allowed
from app.core.config import settings
from app.core.error_codes import coded, passed_on

router = APIRouter(tags=["steam"])

MANAGED = [Depends(writes_allowed("steam"))]  # for every route that changes something there

TIMEOUT_SECONDS = 15.0  # a write is read, write, read back -- three Steam calls


def _call(method: str, path: str, json: Any = None) -> Any:
    url = settings.steam_provider_url
    if not url:
        raise HTTPException(status_code=404, detail="The Steam module is not switched on", headers=coded("module_off"))
    try:
        response = httpx.request(method, f"{url.rstrip('/')}{path}", json=json, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail="Could not reach the Steam module", headers=coded("module_silent"),
        ) from exc
    if response.status_code in (404, 422, 502):
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise HTTPException(status_code=response.status_code, detail=detail, headers=passed_on(response))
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


@router.put("/children/{child_id}/steam/schedule", dependencies=MANAGED)
def put_schedule(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/schedule", body)


@router.put("/children/{child_id}/steam/today", dependencies=MANAGED)
def put_today(child_id: str, body: dict = Body(...)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return _call("PUT", f"/people/{child_id}/today", body)


# ─── Kiosk: renewing the Steam sign-in from the wall screen ───────────────────
#
# The kiosk's ⚙️ shows whether the Steam sign-in still works and, for a parent,
# the QR code to renew it. Safe for a child-reachable screen because:
# - a QR code is only a sign-in *request*: it completes only when someone approves it
#   in their own Steam app, and the module keeps it only if that account is an adult
#   of the children's Steam Family (check_parent) -- a child approving it with their
#   own account is refused and never saved;
# - these routes return only a QR image and a state: never a token, an account name or
#   a link into Admin, and they can't change anything else.
# (The household's broader exposure -- Admin and module ports open on the LAN -- is
# ADR-0049, unchanged by this.)

STEAM_WARN_DAYS = 14


def _module_or_none(method: str, path: str) -> Any:
    try:
        return _call(method, path)
    except HTTPException as exc:
        if exc.status_code == 404:  # module not configured: the kiosk shows nothing
            return None
        raise


@router.get("/kiosk/steam/status")
def kiosk_steam_status() -> dict:
    """{state: off | ok | expiring | expired | unreachable, until: ISO date or null, children: the ids it manages}."""
    from datetime import UTC, datetime

    try:
        status = _module_or_none("GET", "/admin/status")
    except HTTPException:
        return {"state": "unreachable", "until": None}
    if status is None:
        return {"state": "off", "until": None}
    until, children = status.get("expires_at"), status.get("configured_children")
    if not status.get("sign_in_valid"):
        return {"state": "expired", "until": until, "children": children}
    days_left = (datetime.fromisoformat(until) - datetime.now(UTC)).days if until else None
    state = "expiring" if days_left is not None and days_left <= STEAM_WARN_DAYS else "ok"
    return {"state": state, "until": until, "children": children}


@router.post("/kiosk/steam/login/start")
def kiosk_steam_login_start() -> dict:
    return {"qr_svg": _call("POST", "/admin/login/start")["qr_svg"]}


@router.post("/kiosk/steam/login/poll")
def kiosk_steam_login_poll() -> dict:
    """{status: pending | done | expired | idle | refused, qr_svg (when rotated), until}."""
    body = _call("POST", "/admin/login/poll")
    return {"status": body.get("status"), "qr_svg": body.get("qr_svg"), "until": body.get("expires_at")}
