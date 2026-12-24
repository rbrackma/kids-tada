"""Handing Family Link, Steam or Family Safety back to its own app (ADR-0070): Kids-TaDa then
writes nothing there, and children earn nothing there, until a parent takes it over again."""
import httpx
import pytest

from app.core.config import settings
from tests.integration.test_api_screen_time import _create_rule, setup  # noqa: F401 - fixture
from tests.unit.test_tasks import _today

URLS = {"family_link": "familylink_provider_url", "steam": "steam_provider_url", "family_safety": "familysafety_provider_url"}
WRITES = [
    ("family_link", "PUT", "/children/child1/familylink/schedule", {}),
    ("family_link", "POST", "/children/child1/familylink/bonus", {"minutes": 15, "device_id": "d"}),
    ("steam", "PUT", "/children/child1/steam/schedule", {}),
    ("steam", "PUT", "/children/child1/steam/today", {"minutes": 60}),
    ("steam", "POST", "/children/child1/extra-time/steam", {"minutes": 15}),
    ("family_safety", "PUT", "/children/child1/familysafety/schedule", {}),
    ("family_safety", "PUT", "/children/child1/familysafety/today", {"minutes": 60}),
    ("family_safety", "POST", "/children/child1/extra-time/family_safety", {"minutes": 15}),
]


@pytest.fixture
def modules(monkeypatch):
    """Every module configured and answering; what it was asked is recorded."""
    calls = []

    def answer(method, url, json=None, timeout=None):
        calls.append((method, url))
        return httpx.Response(200, json={}, request=httpx.Request(method, url))

    for name in URLS.values():
        monkeypatch.setattr(settings, name, "http://module")
    monkeypatch.setattr(httpx, "request", answer)
    monkeypatch.setattr(httpx, "post", lambda url, json=None, timeout=None: answer("POST", url))
    monkeypatch.setattr(httpx, "get", lambda url, timeout=None: answer("GET", url))
    return calls


def _manage(client, provider, managed):
    response = client.put(f"/screen-time/providers/{provider}/managed", json={"managed": managed})
    assert response.status_code == 200
    return {p["id"]: p["managed"] for p in response.json()}


def _finish_list(client):
    for task in ("devoirs", "dents"):
        assert client.post(f"/children/child1/tasks/{task}_{_today()}/complete").status_code == 200


def _rewards(client):
    return client.get("/children/child1/screen-time/rewards").json()


def test_kids_tada_manages_everything_until_told_otherwise(client, setup):  # noqa: F811
    assert all(p["managed"] for p in client.get("/screen-time/providers").json())
    assert _manage(client, "steam", False) == {"family_link": True, "steam": False, "family_safety": True}
    assert _manage(client, "steam", False)["steam"] is False  # twice is fine
    assert _manage(client, "steam", True)["steam"] is True
    assert client.put("/screen-time/providers/xbox/managed", json={"managed": False}).status_code == 404


@pytest.mark.parametrize("provider, method, path, body", WRITES)
def test_nothing_is_written_once_handed_back(client, setup, modules, provider, method, path, body):  # noqa: F811
    _manage(client, provider, False)
    assert client.request(method, path, json=body).status_code == 409
    assert modules == []

    _manage(client, provider, True)
    assert client.request(method, path, json=body).status_code == 200
    assert len(modules) == 1


def test_reading_still_works(client, setup, modules):  # noqa: F811
    _manage(client, "steam", False)
    assert client.get("/children/child1/steam/schedule").status_code == 200


def test_a_rule_earns_nothing_while_handed_back_and_comes_back_unchanged(client, setup, modules):  # noqa: F811
    _create_rule(client)
    _finish_list(client)
    assert [r["status"] for r in _rewards(client)] == ["pending"]

    _manage(client, "family_link", False)
    assert _rewards(client) == []  # not claimed yet: withdrawn at once
    client.get("/children/child1/tasks")
    assert _rewards(client) == []  # and the next poll doesn't bring it back
    assert client.get("/kiosk/children/child1/playtime").json()["earn"] == []
    assert client.get("/screen-time/rules").json()[0]["active"] is True

    _manage(client, "family_link", True)
    client.get("/children/child1/tasks")
    assert [r["status"] for r in _rewards(client)] == ["pending"]


def test_the_other_part_of_a_linked_reward_is_still_earned(client, setup, modules):  # noqa: F811
    _create_rule(client, also=[{"provider": "steam", "device": "Compte", "minutes": 15}])
    _manage(client, "family_link", False)
    _finish_list(client)
    [reward] = _rewards(client)
    assert reward["provider"] == "steam"
    claimed = client.post(f"/children/child1/screen-time/rewards/{reward['id']}/claim").json()
    assert claimed["status"] == "granted"


def test_time_already_asked_for_is_given_by_hand(client, setup, modules, monkeypatch):  # noqa: F811
    """Held by the module, then handed back: « allow anyway » would write there, so it is refused."""
    _create_rule(client, provider="steam")
    _finish_list(client)
    [reward] = _rewards(client)
    monkeypatch.setattr(httpx, "post", lambda url, json=None, timeout=None: httpx.Response(
        409, json={"detail": {"code": "not_playable_today"}}, request=httpx.Request("POST", url)))
    held = client.post(f"/children/child1/screen-time/rewards/{reward['id']}/claim").json()
    assert held["status"] == "on_hold"

    _manage(client, "steam", False)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("nothing may be written"))
    assert client.post(f"/screen-time/rewards/{reward['id']}/override").status_code == 502
    assert client.post(f"/screen-time/rewards/{reward['id']}/grant").json()["status"] == "granted"


def test_admin_is_told_which_systems_are_set_up(client, monkeypatch):
    """A page per system that has a module here, none for the others (ADR-0082)."""
    monkeypatch.setattr(settings, "steam_provider_url", "http://steam.test")
    monkeypatch.setattr(settings, "familylink_provider_url", "")
    configured = {p["id"]: p["configured"] for p in client.get("/screen-time/providers").json()}
    assert configured["steam"] is True and configured["family_link"] is False
