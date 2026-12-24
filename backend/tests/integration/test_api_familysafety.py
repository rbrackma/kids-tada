"""Admin's Windows limits proxy (app/api/familysafety.py) and the kiosk's status (ADR-0066)."""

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
    monkeypatch.setattr(settings, "familysafety_provider_url", "http://kids-tada-familysafety:8008")
    calls = []

    def fake(method, url, json=None, timeout=None):
        calls.append((method, url, json))
        return calls_response.pop(0)

    calls_response = []
    monkeypatch.setattr(httpx, "request", fake)
    return calls, calls_response


def test_not_configured_is_a_404(client):
    assert client.get("/children/child1/familysafety/schedule").status_code == 404
    assert client.get("/familysafety/status").status_code == 404


def test_reads_and_writes_go_to_the_module(client, module):
    calls, responses = module
    responses.append(FakeResponse(200, {"signed_in": True}))
    assert client.get("/familysafety/status").json() == {"signed_in": True}
    responses.append(FakeResponse(200, {"limits_on": True}))
    assert client.get("/children/child1/familysafety/schedule").json()["limits_on"] is True
    responses.append(FakeResponse(200, {"limits_on": False}))
    client.put("/children/child1/familysafety/schedule", json={"limits_on": False, "days": []})
    responses.append(FakeResponse(200, {"today": {"minutes": 75}}))
    client.put("/children/child1/familysafety/today", json={"minutes": 75})
    base = "http://kids-tada-familysafety:8008"
    assert calls == [
        ("GET", f"{base}/admin/status", None),
        ("GET", f"{base}/people/child1/schedule", None),
        ("PUT", f"{base}/people/child1/schedule", {"limits_on": False, "days": []}),
        ("PUT", f"{base}/people/child1/today", {"minutes": 75}),
    ]


def test_the_apps_are_only_read(client, module):
    calls, responses = module
    responses.append(FakeResponse(200, {"apps": []}))
    assert client.get("/children/child1/familysafety/apps").json() == {"apps": []}
    assert calls[-1][:2] == ("GET", "http://kids-tada-familysafety:8008/people/child1/apps")
    assert client.put("/children/child1/familysafety/apps", json={}).status_code == 405


def test_the_modules_errors_come_through(client, module):
    _, responses = module
    responses.append(FakeResponse(422, {"detail": "'from' must be before 'to'."}))
    r = client.put("/children/child1/familysafety/schedule", json={})
    assert (r.status_code, r.json()["detail"]) == (422, "'from' must be before 'to'.")
    responses.append(FakeResponse(500, {}))
    assert client.get("/children/child1/familysafety/schedule").status_code == 502


def test_an_unreachable_module_is_a_502(client, monkeypatch):
    monkeypatch.setattr(settings, "familysafety_provider_url", "http://kids-tada-familysafety:8008")

    def down(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(httpx, "request", down)
    monkeypatch.setattr(httpx, "get", down)
    assert client.get("/familysafety/status").status_code == 502
    assert client.get("/kiosk/familysafety/status").json() == {"state": "unreachable"}


@pytest.mark.parametrize("health,state", [
    ({"signed_in": True, "sign_in_valid": True}, "ok"),
    ({"signed_in": True, "sign_in_valid": False}, "expired"),
    ({"signed_in": False, "sign_in_valid": None}, "expired"),
    ({"signed_in": True, "sign_in_valid": None}, "unreachable"),
])
def test_the_kiosk_learns_only_a_state_and_whose(client, monkeypatch, health, state):
    assert client.get("/kiosk/familysafety/status").json() == {"state": "off"}
    monkeypatch.setattr(settings, "familysafety_provider_url", "http://kids-tada-familysafety:8008")
    monkeypatch.setattr(httpx, "get", lambda url, timeout: httpx.Response(
        200, json={**health, "child_ids": ["child1"], "account": "never shown"}, request=httpx.Request("GET", url),
    ))
    assert client.get("/kiosk/familysafety/status").json() == {"state": state, "children": ["child1"]}
