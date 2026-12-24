"""Admin's Steam playtime proxy (app/api/steam.py, ADR-0048 follow-up)."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self._payload = status, payload
        self.is_error = status >= 400
        self.headers = {}
        self.text = str(payload)

    def json(self):
        return self._payload


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def module(monkeypatch):
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
    calls = []

    def fake(method, url, json=None, timeout=None):
        calls.append((method, url, json))
        return calls_response.pop(0)

    calls_response = []
    monkeypatch.setattr(httpx, "request", fake)
    return calls, calls_response


def test_not_configured_is_a_404(client):
    assert client.get("/children/child1/steam/schedule").status_code == 404


def test_schedule_is_proxied(client, module):
    calls, responses = module
    responses.append(FakeResponse(200, {"child": "child1", "limits_on": True}))
    assert client.get("/children/child1/steam/schedule").json()["limits_on"] is True
    assert calls == [("GET", "http://kids-tada-steam:8005/people/child1/schedule", None)]


def test_writes_pass_the_body_and_the_modules_errors_through(client, module):
    calls, responses = module
    responses.append(FakeResponse(422, {"detail": "'from' must be before 'to'"}))
    response = client.put("/children/child1/steam/schedule", json={"limits_on": True, "days": []})
    assert response.status_code == 422 and "before" in response.json()["detail"]
    assert calls[0][0] == "PUT" and calls[0][2] == {"limits_on": True, "days": []}

    responses.append(FakeResponse(200, {"today": {"minutes": 150}}))
    assert client.put("/children/child1/steam/today", json={"minutes": 150}).json()["today"]["minutes"] == 150


def test_unreachable_module_is_a_502(client, monkeypatch):
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
    monkeypatch.setattr(httpx, "request", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    assert client.get("/steam/status").status_code == 502


# ─── Kiosk renewal ───────────────────────────────────────────────────────────


def test_kiosk_status_is_off_when_not_configured(client):
    assert client.get("/kiosk/steam/status").json() == {"state": "off", "until": None}


@pytest.mark.parametrize("module_status, state", [
    ({"sign_in_valid": True, "expires_at": "2099-01-01T00:00:00+00:00"}, "ok"),
    ({"sign_in_valid": False, "expires_at": None}, "expired"),
])
def test_kiosk_status(client, module, module_status, state):
    _, responses = module
    responses.append(FakeResponse(200, {"account_name": "parent", **module_status}))
    assert client.get("/kiosk/steam/status").json()["state"] == state


def test_kiosk_status_expiring_soon(client, module):
    from datetime import UTC, datetime, timedelta

    _, responses = module
    soon = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    responses.append(FakeResponse(200, {"sign_in_valid": True, "expires_at": soon}))
    assert client.get("/kiosk/steam/status").json()["state"] == "expiring"


def test_kiosk_login_never_passes_on_an_account_name(client, module):
    _, responses = module
    responses.append(FakeResponse(200, {"qr_svg": "data:image/svg+xml,x", "url": "https://s.team/q/1/1"}))
    assert client.post("/kiosk/steam/login/start").json() == {"qr_svg": "data:image/svg+xml,x"}
    responses.append(FakeResponse(200, {"status": "done", "account_name": "parent_account", "expires_at": "2027-07-12"}))
    body = client.post("/kiosk/steam/login/poll").json()
    assert body == {"status": "done", "qr_svg": None, "until": "2027-07-12"}
