"""Which account is which child's, chosen in Admin (ADR-0078)."""

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_client
from app.core.config import Settings, settings
from app.main import app
from app.models import Grant
from app.services import child_links
from app.services.familylink_client import FamilyLinkClient, FamilyLinkError

A, B = "100000000000000000001", "100000000000000000002"


class Family:
    def __init__(self, error=None):
        self.error = error

    def get_members(self):
        if self.error:
            raise self.error
        return [{"id": A, "name": "Lina", "child": True}]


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
    assert api.get("/admin/links").json() == {"links": {}, "accounts": [{"id": A, "name": "Lina", "child": True}]}
    assert api.put("/admin/links/child1", json={"account_id": A}).json() == {"child1": A}
    assert settings.child("child1").person_id == A
    assert api.put("/admin/links/child1", json={"account_id": None}).json() == {}


def test_without_a_sign_in_the_links_still_show(api):
    api.put("/admin/links/child1", json={"account_id": A})
    app.dependency_overrides[get_client] = lambda: Family(FamilyLinkError("no"))
    assert api.get("/admin/links").json() == {"links": {"child1": A}, "accounts": None}


@pytest.mark.parametrize("account", [A, "kid@example.test"])
def test_one_account_is_one_childs(api, account):
    api.put("/admin/links/child1", json={"account_id": A})
    assert api.put("/admin/links/child2", json={"account_id": account}).status_code == 422
    assert settings.child("child2") is None


def test_old_env_lines_are_taken_over_once(db, monkeypatch):
    old_env(monkeypatch, familylink_child_1_id="child1", familylink_child_1_person_id=A)
    child_links.load(db)
    assert settings.child("child1").person_id == A

    child_links.set_link(db, "child1", B)
    child_links.load(db)  # the next start
    assert settings.child("child1").person_id == B

    child_links.set_link(db, "child1", None)
    child_links.load(db)
    assert settings.children == []


def test_no_change_while_an_app_limit_waits_to_be_put_back(api, db):
    child_links.set_link(db, "child1", A)
    db.add(Grant(reward_id="r1", child_id="child1", app_package="com.example.app", minutes=15))
    db.commit()
    assert api.put("/admin/links/child1", json={"account_id": B}).status_code == 422
    assert settings.child("child1").person_id == A


def test_the_names_given_in_env_are_kept(db, monkeypatch):
    old_env(monkeypatch, familylink_child_1_id="child1", familylink_child_1_person_id=A,
            familylink_child_1_devices="Tablette:dev-1")
    child_links.load(db)
    child_links.set_link(db, "child1", B)
    assert settings.child("child1").devices == {"tablette": "dev-1"}


def test_the_family_as_google_lists_it(monkeypatch):
    client = FamilyLinkClient.__new__(FamilyLinkClient)
    monkeypatch.setattr(client, "_call", lambda *a, **k: (200, {"members": [
        {"userId": A, "profile": {"displayName": "Lina"}, "memberSupervisionInfo": {"isSupervisedMember": True}},
        {"userId": B, "profile": {"displayName": "Parent"}},
    ]}))
    assert client.get_members() == [
        {"id": A, "name": "Lina", "child": True}, {"id": B, "name": "Parent", "child": False},
    ]
