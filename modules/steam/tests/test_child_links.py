"""Which account is which child's, chosen in Admin (ADR-0078)."""

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_client
from app.core.config import Settings, settings
from app.main import app
from app.models import DailyBaseline
from app.services import child_links
from app.services.steam_client import SteamError

A, B = "76561190000000002", "76561190000000003"


class Family:
    def __init__(self, error=None):
        self.error = error

    def get_family(self):
        if self.error:
            raise self.error
        return {"family_group": {"members": [{"steamid": A, "role": 2}, {"steamid": B, "role": 1}]}}


@pytest.fixture(autouse=True)
def _own_children():
    before = settings.children
    yield
    settings.set_children(before)


@pytest.fixture
def api(db):
    settings.set_children([])
    app.dependency_overrides[get_client] = Family
    yield TestClient(app)  # no lifespan: no jobs
    app.dependency_overrides.clear()


def old_env(monkeypatch, **env):
    children = Settings(_env_file=None, **env).children
    monkeypatch.setattr(Settings, "children_from_env", lambda self: children)


def test_the_family_is_offered_and_a_choice_works_at_once(api):
    assert api.get("/admin/links").json() == {"links": {}, "accounts": [
        {"id": A, "name": "", "child": True}, {"id": B, "name": "", "child": False},
    ]}
    assert api.put("/admin/links/child1", json={"account_id": A}).json() == {"child1": A}
    assert settings.child("child1").steamid == A
    assert api.put("/admin/links/child1", json={"account_id": None}).json() == {}


def test_without_a_sign_in_the_links_still_show(api):
    api.put("/admin/links/child1", json={"account_id": A})
    app.dependency_overrides[get_client] = lambda: Family(SteamError("no"))
    assert api.get("/admin/links").json() == {"links": {"child1": A}, "accounts": None}


@pytest.mark.parametrize("account", [A, "kid@example.test"])
def test_one_account_is_one_childs(api, account):
    api.put("/admin/links/child1", json={"account_id": A})
    assert api.put("/admin/links/child2", json={"account_id": account}).status_code == 422
    assert settings.child("child2") is None


def test_old_env_lines_are_taken_over_once(db, monkeypatch):
    old_env(monkeypatch, steam_child_1_id="child1", steam_child_1_steamid=A)
    child_links.load(db)
    assert settings.child("child1").steamid == A

    child_links.set_link(db, "child1", B)
    child_links.load(db)  # the next start
    assert settings.child("child1").steamid == B

    child_links.set_link(db, "child1", None)
    child_links.load(db)
    assert settings.children == []


def test_another_account_starts_the_days_count_again(db):
    child_links.set_link(db, "child1", A)
    db.add(DailyBaseline(child_id="child1", day="2026-12-23", total_seconds=9000))
    db.commit()
    child_links.set_link(db, "child1", B)
    assert db.query(DailyBaseline).count() == 0
