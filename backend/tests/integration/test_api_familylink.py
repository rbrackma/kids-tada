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
