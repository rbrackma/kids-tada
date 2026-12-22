"""The kiosk's 🎮 card: for one child, today's play time in each provider they're linked to
(allowed hours, limit, played, left) and what they can still earn by finishing lists.

Read-only and kiosk-safe: it returns the child's own numbers, never a token, an account
name or a link into Admin. Fetched live by the kiosk on tap, never cached there.
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services import screen_time

router = APIRouter(tags=["kiosk"])

TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class _Provider:
    id: str
    label: str
    url_setting: str


PROVIDERS = (
    _Provider("steam", "Steam", "steam_provider_url"),
    _Provider("family_safety", "Windows", "familysafety_provider_url"),
    _Provider("family_link", "Family Link", "familylink_provider_url"),
)


def _today(provider: _Provider, child_id: str) -> dict | None:
    """The module's /people/{child}/today, or None when this child isn't linked to it."""
    url = getattr(settings, provider.url_setting, "")
    if not url:
        return None
    try:
        response = httpx.get(f"{url.rstrip('/')}/people/{child_id}/today", timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError:
        return {"provider": provider.id, "label": provider.label, "state": "offline"}
    if response.status_code == 422:  # no STEAM_/FAMILYSAFETY_/FAMILYLINK_CHILD_N_* block for this child
        return None
    if response.is_error:
        return {"provider": provider.id, "label": provider.label, "state": "offline"}
    return {"provider": provider.id, "label": provider.label, "state": "ok", **response.json()}


def earnable(rules: list, rewards: list) -> list[dict]:
    """One line per active rule: the minutes, the lists to finish, and where today's
    reward stands (to_earn, or the reward's own status)."""
    by_rule = {r.rule_id: r for r in rewards}
    out = []
    for rule in rules:
        reward = by_rule.get(rule.id)
        out.append({
            "provider": rule.provider,
            "minutes": rule.minutes,
            "bundle_id": rule.bundle_id,
            "task_lists": [{"id": tl.id, "label": tl.label} for tl in screen_time.rule_task_lists(rule)],
            "status": screen_time.reward_status(reward) if reward else "to_earn",
        })
    return out


@router.get("/kiosk/children/{child_id}/playtime")
def kiosk_playtime(child_id: str, db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    providers = [p for p in (_today(prov, child_id) for prov in PROVIDERS) if p is not None]
    rules = [r for r in screen_time.list_rules(db) if r.child_id == child_id and r.active]
    return {
        "child": child_id,
        "providers": providers,
        "earn": earnable(rules, screen_time.list_todays_rewards(db, child_id)),
    }


@router.get("/kiosk/familylink/status")
def kiosk_familylink_status() -> dict:
    """{state: off | ok | expired | unreachable} -- for the kiosk's ⚙️ (orange 📱⚠️ when the
    cookie stopped working). Nothing else: renewing it is done on a computer, from the guide
    the kiosk links to, never through the kiosk."""
    url = settings.familylink_provider_url
    if not url:
        return {"state": "off"}
    try:
        response = httpx.get(f"{url.rstrip('/')}/health", timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        cookie_valid = response.json().get("cookie_valid")
    except (httpx.HTTPError, ValueError):
        return {"state": "unreachable"}
    return {"state": "ok" if cookie_valid else "expired"}  # None = never pasted: renew too


@router.get("/kiosk/familysafety/status")
def kiosk_familysafety_status() -> dict:
    """{state: off | ok | expired | unreachable} -- for the kiosk's ⚙️ (orange 💻⚠️). Signing in
    again is done on the module's own page, on a computer or a phone, never on the kiosk."""
    url = settings.familysafety_provider_url
    if not url:
        return {"state": "off"}
    try:
        response = httpx.get(f"{url.rstrip('/')}/health", timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        health = response.json()
    except (httpx.HTTPError, ValueError):
        return {"state": "unreachable"}
    if health.get("sign_in_valid"):
        return {"state": "ok"}
    # Signed in, but Microsoft can't be asked right now: not a reason to sign in again.
    return {"state": "unreachable" if health.get("signed_in") and health.get("sign_in_valid") is None else "expired"}
