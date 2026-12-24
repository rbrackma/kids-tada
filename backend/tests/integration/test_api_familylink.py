"""Admin's Family Link weekly-schedule proxy (app/api/familylink.py)."""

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
    monkeypatch.setattr(settings, "familylink_provider_url", "http://kids-tada-familylink:8004")
    calls, responses = [], []

    def fake(method, url, json=None, timeout=None):
        calls.append((method, url, json))
        return responses.pop(0)

    monkeypatch.setattr(httpx, "request", fake)
    return calls, responses


def test_not_configured_is_a_404(client):
    assert client.get("/children/child2/familylink/schedule").status_code == 404


def test_schedule_is_proxied_including_the_cached_copy(client, module):
    calls, responses = module
    responses.append(FakeResponse(200, {"source": "cache", "error": "Connexion Family Link expirée", "days": []}))
    assert client.get("/children/child2/familylink/schedule").json()["source"] == "cache"
    assert calls == [("GET", "http://kids-tada-familylink:8004/people/child2/schedule", None)]


def test_a_write_passes_the_body_and_the_modules_errors_through(client, module):
    calls, responses = module
    responses.append(FakeResponse(502, {"detail": "rien n'a changé dans Family Link"}))
    body = {"limits_on": True, "days": [{"day": "monday", "minutes": 30}]}
    response = client.put("/children/child2/familylink/schedule", json=body)
    assert response.status_code == 502 and "rien n'a changé" in response.json()["detail"]
    assert calls[0] == ("PUT", "http://kids-tada-familylink:8004/people/child2/schedule", body)


def test_bonus_minutes_go_through_the_modules_grant(client, module):
    calls, responses = module
    responses += [FakeResponse(200, {"granted": True}), FakeResponse(200, {"granted": True})]
    body = {"minutes": 25, "device_id": "dev-1", "device_label": "Tablette"}

    assert client.post("/children/child2/familylink/bonus", json=body).status_code == 200
    assert client.post("/children/child2/familylink/bonus", json=body).status_code == 200

    (m1, url, sent), (_, _, sent2) = calls
    assert (m1, url) == ("POST", "http://kids-tada-familylink:8004/grant")
    assert sent["minutes"] == 25 and sent["device_id"] == "dev-1" and sent["child"] == "child2"
    assert sent["reward_id"] != sent2["reward_id"]  # pressing twice gives twice


@pytest.mark.parametrize("minutes", [0, -5, 721])
def test_bonus_minutes_out_of_range_are_refused(client, module, minutes):
    response = client.post("/children/child2/familylink/bonus", json={"minutes": minutes, "device_id": "d"})
    assert response.status_code == 422
    assert module[0] == []


def test_session_journal_is_proxied(client, module):
    calls, responses = module
    responses.append(FakeResponse(200, {"check_seconds": 300, "rotate_seconds": 600, "sessions": []}))
    assert client.get("/familylink/sessions").json()["check_seconds"] == 300
    assert calls == [("GET", "http://kids-tada-familylink:8004/admin/sessions", None)]


def test_app_limits_are_passed_on_both_ways(client, module):
    calls, responses = module
    responses += [FakeResponse(200, {"apps": []}), FakeResponse(200, {"apps": []})]
    body = {"limits": [{"package": "game", "minutes": 30}]}
    assert client.get("/children/child2/familylink/apps").json() == {"apps": []}
    assert client.put("/children/child2/familylink/apps", json=body).status_code == 200
    url = "http://kids-tada-familylink:8004/people/child2/apps"
    assert calls == [("GET", url, None), ("PUT", url, body)]
