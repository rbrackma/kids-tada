"""The kiosk's 🎮 card: for one child, today's play time in each provider they're linked to
(allowed hours, limit, played, left) and what they can still earn by finishing lists.

Read-only and kiosk-safe: it returns the child's own numbers, never a token, an account
name or a link into Admin. Never cached on the kiosk, which first asks only whether there is
something to show (`/playtime/linked`, no outside service) and gets the rest in the background.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TypeVar

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services import screen_time

router = APIRouter(tags=["kiosk"])

TIMEOUT_SECONDS = 10.0
LINKED_TIMEOUT_SECONDS = 2.0  # the module answers from its own memory

T = TypeVar("T")


@dataclass(frozen=True)
class _Provider:
    id: str
    label: str
    url_setting: str


PROVIDERS = (
    _Provider("family_link", "Family Link", "familylink_provider_url"),
    _Provider("family_safety", "Family Safety", "familysafety_provider_url"),
    _Provider("steam", "Steam", "steam_provider_url"),
)


def _ask_all(ask: Callable[[_Provider], T]) -> list[T]:
    """Every module at the same time: a child linked to three doesn't wait for one after the other."""
    with ThreadPoolExecutor(max_workers=len(PROVIDERS)) as pool:
        return list(pool.map(ask, PROVIDERS))


def _linked(provider: _Provider, child_id: str) -> bool:
    url = getattr(settings, provider.url_setting, "")
    if not url:
        return False
    try:
        response = httpx.get(f"{url.rstrip('/')}/people/{child_id}/linked", timeout=LINKED_TIMEOUT_SECONDS)
        return not response.is_error and response.json().get("linked") is True
    except (httpx.HTTPError, ValueError):
        return False  # not known: the full answer decides


def _today(provider: _Provider, child_id: str) -> dict | None:
    """The module's /people/{child}/today, or None when this child isn't linked to it."""
    url = getattr(settings, provider.url_setting, "")
    if not url:
        return None
    try:
        response = httpx.get(f"{url.rstrip('/')}/people/{child_id}/today", timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError:
        return {"provider": provider.id, "label": provider.label, "state": "offline"}
    if response.status_code == 422:  # this child has no account linked there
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


@router.get("/kiosk/children/{child_id}/playtime/linked")
def kiosk_playtime_linked(child_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:  # noqa: B008 - FastAPI DI idiom
    """Whether the child has a 🎮 at all. Quick, because no outside service is asked."""
    return {"linked": bool(screen_time.earning_rules(db, child_id)) or any(_ask_all(lambda p: _linked(p, child_id)))}


@router.get("/kiosk/children/{child_id}/playtime")
def kiosk_playtime(child_id: str, db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    providers = [p for p in _ask_all(lambda prov: _today(prov, child_id)) if p is not None]
    return {
        "child": child_id,
        "providers": providers,
        "earn": earnable(screen_time.earning_rules(db, child_id), screen_time.list_todays_rewards(db, child_id)),
    }


@router.get("/kiosk/familylink/status")
def kiosk_familylink_status() -> dict:
    """{state: off | ok | expired | unreachable, children: the ids it manages, null when not known}
    -- for the kiosk's ⚙️ (orange 📱⚠️ when the cookie stopped working) and Admin's Connexions. Nothing else: renewing it is done on a computer, from the guide
    the kiosk links to, never through the kiosk."""
    url = settings.familylink_provider_url
    if not url:
        return {"state": "off"}
    try:
        response = httpx.get(f"{url.rstrip('/')}/health", timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        health = response.json()
    except (httpx.HTTPError, ValueError):
        return {"state": "unreachable"}
    # None = never pasted: renew too
    return {"state": "ok" if health.get("cookie_valid") else "expired", "children": health.get("child_ids")}


@router.get("/kiosk/familysafety/status")
def kiosk_familysafety_status() -> dict:
    """The same for Microsoft Family Safety -- for the kiosk's ⚙️ (orange 💻⚠️). Signing in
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
    children = health.get("child_ids")
    if health.get("sign_in_valid"):
        return {"state": "ok", "children": children}
    # Signed in, but Microsoft can't be asked right now: not a reason to sign in again.
    silent = health.get("signed_in") and health.get("sign_in_valid") is None
    return {"state": "unreachable" if silent else "expired", "children": children}
