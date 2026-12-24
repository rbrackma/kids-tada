"""The kiosk's 🎮 card data (app/api/kiosk_playtime.py)."""

import threading
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import kiosk_playtime
from app.core.config import settings
from app.main import app


class FakeResponse:
    def __init__(self, status, payload=None):
        self.status_code, self._payload = status, payload or {}
        self.is_error = status >= 400
        self.headers = {}

    def json(self):
        return self._payload


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(kiosk_playtime.screen_time, "list_rules", lambda db: [])
    monkeypatch.setattr(kiosk_playtime.screen_time, "list_todays_rewards", lambda db, child: [])
    return TestClient(app)


def test_no_module_configured_means_no_providers(client):
    assert client.get("/kiosk/children/child1/playtime").json() == {"child": "child1", "providers": [], "earn": []}


def test_a_linked_provider_shows_today_and_an_unlinked_one_is_skipped(client, monkeypatch):
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
    monkeypatch.setattr(settings, "familylink_provider_url", "http://kids-tada-familylink:8004")

    def fake_get(url, timeout):
        if "steam" in url:
            return FakeResponse(200, {"limit_minutes": 30, "played_minutes": 10, "remaining_minutes": 20})
        return FakeResponse(422)  # this child has no Family Link

    monkeypatch.setattr(httpx, "get", fake_get)
    [steam] = client.get("/kiosk/children/child1/playtime").json()["providers"]
    assert steam["provider"] == "steam" and steam["state"] == "ok" and steam["remaining_minutes"] == 20


def test_the_button_is_known_without_asking_any_outside_service(client, monkeypatch):
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
    monkeypatch.setattr(settings, "familylink_provider_url", "http://kids-tada-familylink:8004")
    asked = []

    def fake_get(url, timeout):
        asked.append(url)
        return FakeResponse(200, {"linked": "steam" in url and "child1" in url})

    monkeypatch.setattr(httpx, "get", fake_get)
    assert client.get("/kiosk/children/child1/playtime/linked").json() == {"linked": True}
    assert client.get("/kiosk/children/child2/playtime/linked").json() == {"linked": False}
    assert all(url.endswith("/linked") for url in asked)


@pytest.mark.parametrize("answer", [FakeResponse(404), FakeResponse(500), httpx.ConnectError("refused")])
def test_an_older_or_silent_module_leaves_the_button_to_the_full_answer(client, monkeypatch, answer):
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")

    def fake_get(url, timeout):
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(httpx, "get", fake_get)
    assert client.get("/kiosk/children/child1/playtime/linked").json() == {"linked": False}


def test_the_modules_are_asked_at_the_same_time_and_keep_their_order(client, monkeypatch):
    for name in ("steam", "familylink", "familysafety"):
        monkeypatch.setattr(settings, f"{name}_provider_url", f"http://{name}")
    together = threading.Barrier(3, timeout=5)  # breaks when they come one after the other

    def fake_get(url, timeout):
        together.wait()
        return FakeResponse(200, {})

    monkeypatch.setattr(httpx, "get", fake_get)
    providers = client.get("/kiosk/children/child1/playtime").json()["providers"]
    assert [p["provider"] for p in providers] == ["family_link", "family_safety", "steam"]


def test_an_unreachable_module_is_offline_not_an_error(client, monkeypatch):
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    [steam] = client.get("/kiosk/children/child1/playtime").json()["providers"]
    assert steam == {"provider": "steam", "label": "Steam", "state": "offline"}


def test_earnable_lists_each_active_rule_with_todays_status(monkeypatch):
    monkeypatch.setattr(kiosk_playtime.screen_time, "rule_task_lists",
                        lambda rule: [SimpleNamespace(id="L1", label="Soir")])
    monkeypatch.setattr(kiosk_playtime.screen_time, "reward_status", lambda reward: reward.status)
    rules = [SimpleNamespace(id=1, provider="steam", minutes=30, bundle_id=None), SimpleNamespace(id=2, provider="steam", minutes=20, bundle_id="b")]
    rewards = [SimpleNamespace(rule_id=2, status="granted")]
    assert kiosk_playtime.earnable(rules, rewards) == [
        {"provider": "steam", "minutes": 30, "bundle_id": None, "task_lists": [{"id": "L1", "label": "Soir"}], "status": "to_earn"},
        {"provider": "steam", "minutes": 20, "bundle_id": "b", "task_lists": [{"id": "L1", "label": "Soir"}], "status": "granted"},
    ]


@pytest.mark.parametrize("cookie_valid, state", [(True, "ok"), (False, "expired"), (None, "expired")])
def test_kiosk_familylink_status(client, monkeypatch, cookie_valid, state):
    monkeypatch.setattr(settings, "familylink_provider_url", "http://kids-tada-familylink:8004")

    class Health(FakeResponse):
        def raise_for_status(self):
            pass

    monkeypatch.setattr(httpx, "get", lambda url, timeout: Health(200, {"status": "ok", "cookie_valid": cookie_valid, "child_ids": ["child1"]}))
    assert client.get("/kiosk/familylink/status").json() == {"state": state, "children": ["child1"]}


def test_kiosk_familylink_status_off_and_unreachable(client, monkeypatch):
    assert client.get("/kiosk/familylink/status").json() == {"state": "off"}
    monkeypatch.setattr(settings, "familylink_provider_url", "http://kids-tada-familylink:8004")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    assert client.get("/kiosk/familylink/status").json() == {"state": "unreachable"}
