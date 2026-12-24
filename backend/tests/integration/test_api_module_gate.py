"""Admin reaches a module only through the backend, and only what a parent uses (ADR-0084, step 1)."""
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.module_gate import MODULES
from app.core.config import settings
from app.main import app
from app.services import household
from tests.integration.test_api_household import api, db  # noqa: F401 - fixtures

REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def asked(monkeypatch):
    """Every request that reaches a module."""
    seen = []

    def answer(method, url, **rest):
        seen.append((method, str(httpx.Request(method, url, params=rest["params"]).url), rest["content"], rest["headers"]))
        return httpx.Response(200, json=[1], headers={"X-Total-Count": "7", "Set-Cookie": "a=b", "Server": "module"})

    monkeypatch.setattr(httpx, "request", answer)
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
    monkeypatch.setattr(settings, "storage_provider_url", "")
    return seen


def test_a_request_passes_with_its_query_and_body(api, asked):  # noqa: F811
    answer = api.put("/modules/steam/admin/links/child1?a=1&a=2", content=b'{"x":1}',
                     headers={"Content-Type": "application/json", "Authorization": "secret"})
    method, url, body, headers = asked[0]
    assert (method, url, body) == ("PUT", "http://kids-tada-steam:8005/admin/links/child1?a=1&a=2", b'{"x":1}')
    # Neither the cookie of the code nor anything else of the browser's is the module's business.
    assert set(headers) <= {"accept", "accept-language", "content-type"}
    assert answer.json() == [1] and answer.headers["x-total-count"] == "7"
    assert "set-cookie" not in answer.headers and "server" not in answer.headers


def test_a_module_that_runs_without_being_connected_is_found(api, asked):  # noqa: F811
    api.get("/modules/files/admin/provider")
    assert asked[0][1] == "http://kids-tada-storage:8003/admin/provider"


@pytest.mark.parametrize("address", [
    "steam/grant", "steam/people/child1/today", "steam/admin", "steam/admin/%2e%2e/grant", "steam/admin/..%2Fgrant",
    "steam/admin//grant", "steam/admin%5C..%5Cgrant", "steam/docs", "steam/memory", "elsewhere/admin/status", "steam/sync/x",
])
def test_nothing_that_gives_time_passes(api, asked, address):  # noqa: F811
    for method in ("GET", "POST", "PUT"):
        assert api.request(method, f"/modules/{address}").status_code in (404, 405), address
    assert asked == []


def test_without_the_code_nothing_reaches_a_module(api, asked):  # noqa: F811
    assert api.put("/admin/lock", json={"code": "402913"}).status_code == 204
    stranger = TestClient(app)
    for name in MODULES:
        assert stranger.get(f"/modules/{name}/admin/status").status_code == 401
        assert stranger.post(f"/modules/{name}/admin/cookie", json={}).status_code == 401
    assert asked == []
    assert api.get("/modules/steam/admin/status").status_code == 200


def test_a_silent_module_says_so(api, monkeypatch):  # noqa: F811
    def refuse(*args, **kwargs):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "request", refuse)
    answer = api.get("/modules/steam/admin/status")
    assert (answer.status_code, answer.headers["X-Error-Code"]) == (502, "module_silent")


def test_the_addresses_are_those_of_compose():
    known = {*(address for _, address in household._ADDRESSES.values()), *household.SCHOOLS.values()}
    assert {usual for _, usual in MODULES.values()} <= known
    assert all(hasattr(settings, setting) for setting, _ in MODULES.values())


def test_admin_asks_for_no_unknown_module():
    used = set()
    for file in (REPO / "frontend/apps/admin/src").rglob("*.ts*"):
        used |= set(re.findall(r"moduleApi\('(\w+)'\)", file.read_text(encoding="utf-8")))
    assert used and used <= set(MODULES)
