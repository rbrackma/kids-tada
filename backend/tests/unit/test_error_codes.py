"""Why a request failed, as a code Admin writes in the household's language (ADR-0051)."""
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.error_codes import HEADER, passed_on
from app.main import app

REPO = Path(__file__).resolve().parents[3]
SOURCES = [REPO / "backend" / "app", *(REPO / "modules").glob("*/app")]


def _codes_sent() -> set[str]:
    text = "\n".join(p.read_text(encoding="utf-8") for root in SOURCES for p in root.rglob("*.py"))
    found = set(re.findall(r'coded\("(\w+)"\)', text)) | set(re.findall(r'"X-Error-Code": "(\w+)"', text))
    # Given to an exception, or chosen by its kind.
    found |= set(re.findall(r'RulesError\(.*, "(name_\w+)"\)', text))
    return found | {"refused", "module_silent", "module_off", "managed_elsewhere"}


def test_admin_has_a_sentence_for_every_code():
    """TypeScript then wants each one in the three languages."""
    catalog = (REPO / "frontend/apps/admin/src/i18n/fr.ts").read_text(encoding="utf-8")
    known = set(re.findall(r"^      (\w+): ", catalog[catalog.rindex("\n  failure: {"):], re.MULTILINE))

    sent = _codes_sent()
    assert len(sent) > 10  # the search itself still works
    assert sent - known == set()


@pytest.fixture
def steam(monkeypatch):
    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")

    def answer(response):
        monkeypatch.setattr(httpx, "request", lambda *a, **k: response)

    return answer


def test_a_modules_code_reaches_admin_with_its_sentence(steam):
    steam(httpx.Response(502, json={"detail": "expired"}, headers={HEADER: "signed_out"}))

    response = TestClient(app).get("/steam/status", headers={"Origin": "http://nas:9999"})

    assert (response.status_code, response.json()["detail"], response.headers[HEADER]) == (502, "expired", "signed_out")
    assert HEADER in response.headers["access-control-expose-headers"]  # or the browser hides it


def test_a_module_from_before_the_codes_still_answers(steam):
    steam(httpx.Response(502, json={"detail": "expired"}))

    response = TestClient(app).get("/steam/status")

    assert response.json()["detail"] == "expired" and HEADER not in response.headers
    assert passed_on(httpx.Response(502)) is None


def test_a_module_that_is_off_or_silent_says_which(monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(settings, "steam_provider_url", "")
    assert client.get("/steam/status").headers[HEADER] == "module_off"

    def refuse(*args, **kwargs):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
    monkeypatch.setattr(httpx, "request", refuse)
    assert client.get("/steam/status").headers[HEADER] == "module_silent"
