"""The children, the coins and the modules' switches, set in Admin instead of .env (ADR-0078)."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, settings
from app.db.session import Base, get_db
from app.main import app
from app.models import TaskSourceSettings
from app.services import household, task_lists, task_provider

LINA = {"name": "Lina", "color": "#e11d74"}


@pytest.fixture
def db(monkeypatch, tmp_path):
    """A new household, and the global settings as they were once the test is over."""
    kept = {name: getattr(settings, name) for name in (*household.NUMBERS, *household._ADDRESSES, "homework_provider_url")}
    children = settings.children
    monkeypatch.setattr(settings, "secrets_dir", str(tmp_path))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as session:
        yield session
    settings._children = children
    for name, value in kept.items():
        setattr(settings, name, value)
    task_provider._provider = None


@pytest.fixture
def api(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def names(api):
    return [c["name"] for c in api.get("/config").json()["children"]]


def remove(api, child_id, name):
    return api.request("DELETE", f"/admin/household/children/{child_id}", json={"name": name})


def test_admin_decides_whatever_an_old_env_says(db, api, tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("CHILD_1_ID=child1\nCHILD_1_NAME=Lina\nCOIN_MODE=shared\n", encoding="utf-8")
    assert Settings(_env_file=env, demo_mode=False).children == []

    monkeypatch.setattr(settings, "homework_coin_value", 9)  # as an old line would
    household.start(db)
    assert settings.homework_coin_value == 1
    api.post("/admin/household/children", json=LINA)
    api.put("/admin/household/values", json={"homework_coin_value": 5})
    settings.set_children([])
    household.start(db)  # the next start
    assert names(api) == ["Lina"]
    assert settings.homework_coin_value == 5


def test_a_first_child_replaces_the_sample_one_without_a_restart(db, api, monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    household.start(db)
    assert api.get("/config").json()["demo"] is True
    assert isinstance(task_provider.get_task_provider(settings.children[0]), task_provider.DemoTaskProvider)

    assert api.post("/admin/household/children", json=LINA).json()["id"] == "child1"
    assert names(api) == ["Lina"]
    assert not isinstance(task_provider._provider, task_provider.DemoTaskProvider)


def test_a_removed_child_keeps_its_id_and_comes_back(db, api):
    api.post("/admin/household/children", json=LINA)
    remove(api, "child1", "Lina")
    # Never the removed child's id: a new child must not find their coins.
    assert api.post("/admin/household/children", json={**LINA, "name": "Hugo"}).json()["id"] == "child2"
    assert [c["id"] for c in api.get("/admin/household/children").json()["removed"]] == ["child1"]
    api.post("/admin/household/children/child1/restore")
    assert names(api) == ["Hugo", "Lina"]


@pytest.mark.parametrize("change", [{"name": "  "}, {"color": "red"}, {"google_file": "../.env"}])
def test_a_child_that_is_not_right_is_refused(db, api, change):
    assert api.post("/admin/household/children", json={**LINA, **change}).status_code == 422
    assert api.put("/admin/household/children/child9", json=LINA).status_code == 404


TOKEN = {"refresh_token": "made-up", "client_id": "id", "client_secret": "secret"}


def google_says(monkeypatch, state):
    from app.services import gtasks_sync

    monkeypatch.setattr(gtasks_sync, "connection_state", lambda _file: state)


def test_a_google_token_is_kept_encrypted_and_offered(db, api, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{(tmp_path / 'data.db').as_posix()}")
    google_says(monkeypatch, "ok")
    name = api.post("/admin/household/google-token", json={"content": json.dumps(TOKEN)}).json()["google_file"]
    assert api.get("/admin/household/children").json()["google_tokens"] == [name]
    assert b"made-up" not in (tmp_path / name).read_bytes()
    # A brother or sister can use the same one.
    for child in (LINA, {**LINA, "name": "Hugo"}):
        assert api.post("/admin/household/children", json={**child, "google_file": name}).status_code == 201

    google_says(monkeypatch, "token_invalid")
    check = api.get("/admin/household/google-check", params={"file": name})
    assert check.json() == {"state": "token_invalid"}
    assert api.get("/admin/household/google-check", params={"file": "../.env"}).status_code == 404


def test_a_google_file_that_does_not_work_says_why_and_is_not_kept(db, api, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{(tmp_path / 'data.db').as_posix()}")

    def upload(content):
        answer = api.post("/admin/household/google-token", json={"content": json.dumps(content)})
        assert "made-up" not in answer.text
        return answer.status_code, answer.json()["detail"]

    assert upload({}) == (422, "not_a_token")
    assert upload({"installed": {"client_id": "id"}}) == (422, "credentials_file")
    for state, status in [("token_invalid", 422), ("api_disabled", 422), ("unreachable", 502)]:
        google_says(monkeypatch, state)
        assert upload(TOKEN) == (status, state)
    assert household.google_tokens() == []


def test_values_out_of_range_are_refused(db, api):
    assert api.put("/admin/household/values", json={"homework_max_extra_days": 99}).status_code == 422
    assert api.put("/admin/household/values", json={"default_coin_value": 2}).json()["default_coin_value"] == 2
    assert settings.default_coin_value == 2


class TestModules:
    def test_a_profile_is_the_only_switch(self, db, monkeypatch):
        monkeypatch.setenv("COMPOSE_PROFILES", "steam,classify")
        household.start(db)
        assert settings.steam_provider_url == "http://kids-tada-steam:8005"
        assert settings.documents_provider_url == "http://kids-tada-scanner-classifier:8002"
        assert settings.familylink_provider_url == ""

    def test_outside_compose_an_address_stays(self, db, monkeypatch):
        monkeypatch.delenv("COMPOSE_PROFILES", raising=False)
        monkeypatch.setattr(settings, "steam_provider_url", "http://127.0.0.1:8005")
        household.start(db)
        assert settings.steam_provider_url == "http://127.0.0.1:8005"

    def test_the_school_is_chosen_in_admin(self, db, api, monkeypatch):
        monkeypatch.setattr(settings, "homework_provider_url", household.SCHOOLS["pronote"])
        household.start(db)
        assert api.put("/admin/household/values", json={"school_module": "schulmanager"}).json()["school_module"] == "schulmanager"
        assert settings.homework_provider_url == household.SCHOOLS["schulmanager"]

    @pytest.mark.parametrize(("given", "school"), [("schulmanager", "schulmanager"), ("pronote", "schulmanager")])
    def test_a_german_household_stays_german(self, db, monkeypatch, given, school):
        """With the old second switch, or with the profile alone."""
        monkeypatch.setenv("COMPOSE_PROFILES", "schulmanager")
        monkeypatch.setattr(settings, "homework_provider_url", household.SCHOOLS[given])
        household.start(db)
        assert household.values(db)["school_module"] == school

    def test_a_school_at_its_own_address_is_left_alone(self, db, monkeypatch):
        monkeypatch.setattr(settings, "homework_provider_url", "http://127.0.0.1:8001")
        household.start(db)
        assert settings.homework_provider_url == "http://127.0.0.1:8001"
        assert household.values(db)["school_module"] is None


class TestLinks:
    def test_goes_to_the_module(self, db, api, monkeypatch):
        from app.api import steam

        api.post("/admin/household/children", json=LINA)
        calls = []
        monkeypatch.setattr(steam, "_call", lambda *a: calls.append(a) or {"child1": "76561190000000002"})
        assert api.put("/admin/child-links/steam/child1", json={"account_id": "76561190000000002"}).status_code == 200
        assert calls == [("PUT", "/admin/links/child1", {"account_id": "76561190000000002"})]
        assert api.put("/admin/child-links/steam/child9", json={"account_id": None}).status_code == 404

    def test_a_module_that_is_off(self, db, api, monkeypatch):
        monkeypatch.setattr(settings, "steam_provider_url", "")
        assert api.get("/admin/child-links/steam").status_code == 404
        assert api.get("/admin/child-links/other").status_code == 404


def test_a_child_is_removed_only_with_their_name(db, api, monkeypatch):
    api.post("/admin/household/children", json=LINA)
    assert remove(api, "child1", "Hugo").json() == {"detail": "wrong_name"}
    assert api.delete("/admin/household/children/child1").status_code == 422
    assert names(api) == ["Lina"]
    assert remove(api, "child1", "lina").status_code == 204
    assert [c["name"] for c in api.get("/admin/household/children").json()["removed"]] == ["Lina"]


def test_a_locked_household_removes_a_child_only_on_the_nas(db, api, monkeypatch, capsys):
    from app import remove_child

    api.post("/admin/household/children", json=LINA)
    assert api.get("/admin/household/children").json()["deletion_only_on_nas"] is False
    monkeypatch.setattr(settings, "child_deletion_only_on_nas", True)
    assert remove(api, "child1", "Lina").status_code == 403
    assert api.get("/admin/household/children").json()["deletion_only_on_nas"] is True
    assert names(api) == ["Lina"]

    monkeypatch.setattr(remove_child, "SessionLocal", sessionmaker(bind=db.get_bind()))
    assert remove_child.main([]) == 0
    assert "child1: Lina" in capsys.readouterr().out
    assert remove_child.main(["child9"]) == 2
    monkeypatch.setattr("builtins.input", lambda _: "Hugo")
    assert remove_child.main(["child1"]) == 1
    monkeypatch.setattr("builtins.input", lambda _: "Lina")
    assert remove_child.main(["child1"]) == 0
    db.expire_all()
    assert [c.name for c in household.removed_children(db)] == ["Lina"]


def test_the_lock_is_a_line_in_env():
    assert Settings(_env_file=None, demo_mode=False).child_deletion_only_on_nas is False
    assert Settings(_env_file=None, demo_mode=False, child_deletion_only_on_nas="true").child_deletion_only_on_nas is True


def on_main_screen(api):
    return {c["name"]: c["on_main_screen"] for c in api.get("/config").json()["children"]}


def show(api, child_id, shown):
    return api.put(f"/admin/household/children/{child_id}/main-screen", json={"shown": shown})


def test_a_child_can_leave_the_main_screen_and_come_back(api):
    api.post("/admin/household/children", json=LINA)
    api.post("/admin/household/children", json={**LINA, "name": "Hugo"})
    assert on_main_screen(api) == {"Lina": True, "Hugo": True}

    assert show(api, "child1", False).status_code == 204
    assert show(api, "child1", False).status_code == 204  # twice changes nothing
    assert on_main_screen(api) == {"Lina": False, "Hugo": True}
    # Saving the child's name or colour doesn't bring them back.
    api.put("/admin/household/children/child1", json={**LINA, "color": "#2563eb"})
    assert api.get("/admin/household/children").json()["hidden_from_main_screen"] == ["child1"]

    show(api, "child1", True)
    assert on_main_screen(api) == {"Lina": True, "Hugo": True}
    assert show(api, "child9", False).status_code == 404


def test_each_child_has_an_address_of_their_own(api):
    names = ["Emma", "Anne-Lise", "Émma", "Zoë Lou", "Api", "🦊", "Œdipe"]
    for name in names:
        assert api.post("/admin/household/children", json={**LINA, "name": name}).status_code == 201
    expected = ["emma", "annelise", "emma2", "zoelou", "api2", "enfant", "oedipe"]
    assert [c["address"] for c in api.get("/config").json()["children"]] == expected
    # Admin shows the same ones, also for a child who isn't on the main screen.
    show(api, "child2", False)
    assert list(api.get("/admin/household/children").json()["addresses"].values()) == expected


def test_a_mission_nobody_can_see_ends_without_penalty(api):
    for name in ("Lina", "Hugo"):
        api.post("/admin/household/children", json={**LINA, "name": name, "coin_pool": True})

    def start(**target):
        body = {"label": "tablette", "duration_seconds": 600, "penalty_coins": 3, "mode": "stop", **target}
        return api.post("/countdowns", json=body).json()["id"]

    lina, hugo, both = start(child_id="child1"), start(child_id="child2"), start(pool=True)

    def running():
        return {c["id"] for c in api.get("/countdowns").json() if not c["cancelled"]}

    show(api, "child1", False)
    assert running() == {hugo, both}  # Hugo still sees the one for both
    show(api, "child2", False)
    assert running() == set()
    assert lina not in running()
    assert not any(c["penalty_applied"] for c in api.get("/countdowns").json())


def test_a_new_child_uses_google_only_when_it_was_picked(db, api, monkeypatch):
    monkeypatch.setattr(household, "google_tokens", lambda: ["t.json"])
    db.add(TaskSourceSettings(id="global", source="builtin"))
    db.commit()
    api.post("/admin/household/children", json=LINA)
    api.post("/admin/household/children", json={"name": "Hugo", "color": "#2563eb", "google_file": "t.json"})
    assert [task_lists.get_source(db, c.id) for c in settings.children] == ["builtin", "google"]
