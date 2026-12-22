"""
Integration tests for the screen-time reward API (app/api/screen_time.py, ADR-0046 step 1).

End to end through the real app: a parent creates a rule on one Google Tasks list, the
child finishes the list on the kiosk, claims the reward, and the parent grants it.
Tasks come from an in-memory provider — no Google involved.

To run just this file:
    pytest tests/integration/test_api_screen_time.py -v
"""
import httpx
import pytest

from app.core.config import settings
from tests.unit.test_screen_time import FakeProviderWithGroups
from tests.unit.test_tasks import _today


@pytest.fixture
def setup(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app import models  # noqa: F401 — register models on Base before create_all
    from app.core.config import ChildConfig, settings
    from app.db.session import Base, get_db
    from app.main import app
    from app.services import task_provider

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Child 1", "", "#f6bf26", "creds.json", "token1.json"),
        ChildConfig("child2", "Child 2", "", "#4285f4", "creds.json", "token2.json"),
    ])
    provider = FakeProviderWithGroups()
    provider.add_task("child1", "devoirs", "Devoirs", section="soir")
    provider.add_task("child1", "dents", "Dents", section="soir")
    monkeypatch.setattr(task_provider, "_provider", provider)

    yield provider

    app.dependency_overrides.clear()


def _create_rule(client, **overrides):
    body = {
        "provider": "family_link", "task_list_ids": ["soir"], "device": "Tablette", "app": "Minecraft",
        "minutes": 20, **overrides,
    }
    return client.post("/children/child1/screen-time/rules", json=body)


def test_full_flow(client, setup):
    assert client.get("/children/child1/task-groups").json() == [
        {"id": "soir", "label": "soir", "title": "soir"}
    ]
    assert [p["id"] for p in client.get("/screen-time/providers").json()] == ["family_link", "steam", "family_safety"]
    rule = _create_rule(client).json()
    assert rule["task_list_label"] == "soir" and rule["active"] is True
    assert rule["provider"] == "family_link"

    for task in ("devoirs", "dents"):
        assert client.post(f"/children/child1/tasks/{task}_{_today()}/complete").status_code == 200

    [reward] = client.get("/children/child1/screen-time/rewards").json()
    assert (reward["status"], reward["minutes"], reward["app"]) == ("pending", 20, "Minecraft")
    assert reward["provider"] == "family_link"

    claimed = client.post(f"/children/child1/screen-time/rewards/{reward['id']}/claim")
    assert claimed.json()["status"] == "claimed"
    assert client.post(f"/children/child1/screen-time/rewards/{reward['id']}/claim").status_code == 409

    [in_admin] = client.get("/screen-time/rewards").json()
    assert in_admin["status"] == "claimed"

    assert client.post(f"/screen-time/rewards/{reward['id']}/grant").json()["status"] == "granted"
    assert client.post(f"/screen-time/rewards/{reward['id']}/grant").status_code == 409


def test_another_child_cannot_claim(client, setup):
    _create_rule(client)
    for task in ("devoirs", "dents"):
        client.post(f"/children/child1/tasks/{task}_{_today()}/complete")
    [reward] = client.get("/children/child1/screen-time/rewards").json()

    assert client.post(f"/children/child2/screen-time/rewards/{reward['id']}/claim").status_code == 403


def test_rule_on_a_list_that_is_not_the_childs_is_refused(client, setup):
    assert _create_rule(client, task_list_ids=["someone-elses"]).status_code == 400


def test_rule_validation(client, setup):
    assert _create_rule(client, provider="xbox").status_code == 400  # not offered
    body = {"task_list_ids": ["soir"], "device": "Tablette", "minutes": 20}
    assert client.post("/children/child1/screen-time/rules", json=body).status_code == 422  # provider is required
    assert _create_rule(client, minutes=0).status_code == 400
    assert _create_rule(client, device="").status_code == 400


def test_unknown_child(client, setup):
    assert client.get("/children/nobody/task-groups").status_code == 404


def test_update_and_delete_rule(client, setup):
    rule = _create_rule(client).json()
    updated = client.put(
        f"/screen-time/rules/{rule['id']}",
        json={"device": "Téléphone", "app": None, "minutes": 30, "active": False},
    ).json()
    assert (updated["device"], updated["app"], updated["minutes"], updated["active"]) == ("Téléphone", None, 30, False)

    assert client.delete(f"/screen-time/rules/{rule['id']}").status_code == 204
    assert client.get("/screen-time/rules").json() == []
    assert client.delete(f"/screen-time/rules/{rule['id']}").status_code == 404


def test_provider_failure_reading_lists_is_a_502(client, setup, monkeypatch):
    def broken(child):
        raise RuntimeError("Google is down")

    monkeypatch.setattr(setup, "list_groups", broken)
    assert client.get("/children/child1/task-groups").status_code == 502


def test_a_rule_on_several_lists_needs_every_one_of_them_done(client, setup):
    """ADR-0046 follow-up: a rule can require more than one list, earned only once every
    task of every one of them is done today."""
    setup.add_task("child1", "lit", "Faire son lit", section="matin")

    rule = _create_rule(client, task_list_ids=["soir", "matin"]).json()
    assert [tl["id"] for tl in rule["task_lists"]] == ["soir", "matin"]

    for task in ("devoirs", "dents"):
        client.post(f"/children/child1/tasks/{task}_{_today()}/complete")
    assert client.get("/children/child1/screen-time/rewards").json() == []  # "soir" alone isn't enough

    client.post(f"/children/child1/tasks/lit_{_today()}/complete")
    [reward] = client.get("/children/child1/screen-time/rewards").json()
    assert [tl["id"] for tl in reward["task_lists"]] == ["soir", "matin"]


def test_rule_round_trips_the_catalog_device_and_app_choices(client, setup):
    """A rule created by picking a real device/apps from the Family Link dropdown
    carries them through creation and an edit, same as device/app already do."""
    app_choices = [{"package": "com.example.minecraft", "label": "Minecraft"}]
    rule = _create_rule(client, device_id="device-1", app_choices=app_choices, offer_whole_device=True).json()
    assert rule["device_id"] == "device-1"
    assert rule["app_choices"] == app_choices
    assert rule["offer_whole_device"] is True

    updated = client.put(
        f"/screen-time/rules/{rule['id']}",
        json={
            "device": "Tablette", "app": "Minecraft", "minutes": 20, "active": True,
            "device_id": "device-1", "app_choices": app_choices, "offer_whole_device": True,
        },
    ).json()
    assert updated["device_id"] == "device-1"
    assert updated["app_choices"] == app_choices
    assert updated["offer_whole_device"] is True


def test_claiming_a_multi_choice_reward_lets_the_child_pick(client, setup):
    """A rule with 2+ effective options (app choices, or whole device) leaves the reward's
    `app` null until the child claims it with one of the listed choices (ADR-0046 follow-up)."""
    app_choices = [
        {"package": "com.example.minecraft", "label": "Minecraft"},
        {"package": "com.example.youtube", "label": "YouTube"},
    ]
    _create_rule(client, app_choices=app_choices, offer_whole_device=True, app=None)

    for task in ("devoirs", "dents"):
        client.post(f"/children/child1/tasks/{task}_{_today()}/complete")

    [reward] = client.get("/children/child1/screen-time/rewards").json()
    assert reward["app"] is None
    assert reward["app_choices"] == app_choices
    assert reward["offer_whole_device"] is True

    bad = client.post(
        f"/children/child1/screen-time/rewards/{reward['id']}/claim", json={"app_package": "com.evil.app"},
    )
    assert bad.status_code == 422
    assert client.get("/children/child1/screen-time/rewards").json()[0]["status"] == "pending"

    claimed = client.post(
        f"/children/child1/screen-time/rewards/{reward['id']}/claim", json={"app_package": "com.example.youtube"},
    ).json()
    assert claimed["status"] == "claimed"
    assert claimed["app"] == "YouTube"


def test_familylink_catalog_is_a_404_when_not_configured(client, setup):
    assert client.get("/children/child1/screen-time/familylink-catalog").status_code == 404


def test_familylink_catalog_proxies_the_module(client, setup, monkeypatch):
    monkeypatch.setattr(settings, "familylink_provider_url", "http://kids-tada-familylink:8004")
    catalog = {"devices": [{"id": "device-1", "label": "Tablette"}], "apps": []}
    monkeypatch.setattr(
        httpx, "get",
        lambda url, timeout: httpx.Response(200, json=catalog, request=httpx.Request("GET", url)),
    )

    response = client.get("/children/child1/screen-time/familylink-catalog")

    assert response.status_code == 200
    assert response.json() == catalog


def test_familylink_catalog_is_a_502_when_the_module_is_unreachable(client, setup, monkeypatch):
    monkeypatch.setattr(settings, "familylink_provider_url", "http://kids-tada-familylink:8004")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))

    assert client.get("/children/child1/screen-time/familylink-catalog").status_code == 502


def test_a_rule_giving_time_in_two_places(client, setup):
    rule = _create_rule(client, provider="steam", device_id=None,
                        also=[{"provider": "family_safety", "device": "PC", "minutes": 20}]).json()
    rules = client.get("/screen-time/rules").json()
    assert {(r["provider"], r["bundle_id"]) for r in rules} == {
        ("steam", rule["bundle_id"]), ("family_safety", rule["bundle_id"])}
    assert rule["bundle_id"]

    again = {"provider": "steam", "device": "PC", "minutes": 5}
    assert client.post(f"/screen-time/rules/{rule['id']}/also", json=again).status_code == 409
    assert client.post(f"/screen-time/rules/{rule['id']}/also", json={**again, "provider": "xbox"}).status_code == 400
    assert client.post("/screen-time/rules/999/also", json=again).status_code == 404
    third = client.post(f"/screen-time/rules/{rule['id']}/also",
                        json={"provider": "family_link", "device": "Tablette", "minutes": 10})
    assert third.json()["bundle_id"] == rule["bundle_id"]


def test_the_same_place_twice_is_refused(client, setup):
    response = _create_rule(client, provider="steam", also=[{"provider": "steam", "device": "PC", "minutes": 20}])
    assert response.status_code == 400
