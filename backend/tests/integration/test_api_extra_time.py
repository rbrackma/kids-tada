"""« ＋ Temps en plus » for Steam and Windows (app/api/extra_time.py, ADR-0077).

Handed back to its own app: test_api_provider_control.py."""

import httpx
import pytest

from app.core.config import settings


@pytest.fixture
def module(monkeypatch):
    monkeypatch.setattr(settings, "steam_provider_url", "http://steam.test")
    monkeypatch.setattr(settings, "familysafety_provider_url", "http://windows.test")
    sent, answers = [], []

    def fake(url, json=None, timeout=None):
        sent.append((url, json))
        status, body = answers.pop(0)
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake)
    return sent, answers


def give(client, provider="steam", **body):
    return client.post(f"/children/child1/extra-time/{provider}", json={"minutes": 30, **body})


def test_each_press_is_a_grant_of_its_own(client, module):
    sent, answers = module
    answers += [(200, {"granted": True})] * 2
    assert give(client).json() == {"given": True, "reason": None}
    give(client, "family_safety", outside_hours=True)
    assert [url for url, _ in sent] == ["http://steam.test/grant", "http://windows.test/grant"]
    first, second = (body for _, body in sent)
    assert (first["child"], first["minutes"], first["allow_outside_hours"]) == ("child1", 30, False)
    assert second["allow_outside_hours"] is True
    assert first["reward_id"] != second["reward_id"]


@pytest.mark.parametrize("code", ["not_playable_today", "locked_by_parent"])
def test_when_the_module_wants_a_yes_first_nothing_is_given(client, module, code):
    module[1].append((409, {"detail": {"code": code, "message": "…"}}))
    assert give(client).json() == {"given": False, "reason": code}


def test_a_refusal_is_told(client, module):
    module[1].append((502, {"detail": "Steam sign-in expired"}))
    answer = give(client)
    assert (answer.status_code, answer.json()["detail"]) == (502, "Steam sign-in expired")


@pytest.mark.parametrize("minutes", [0, 721])
def test_minutes_are_bounded(client, module, minutes):
    assert give(client, minutes=minutes).status_code == 422


def test_not_configured_is_a_404(client, monkeypatch):
    monkeypatch.setattr(settings, "steam_provider_url", "")
    assert give(client).status_code == 404
