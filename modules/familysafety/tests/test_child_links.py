"""Which account is which child's, chosen in Admin (ADR-0078)."""

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_client
from app.core.config import settings
from app.main import app
from app.models import RaisedDay
from app.services import child_links
from app.services.familysafety_client import FamilySafetyError

A, B = "9000000000000002", "9000000000000003"


class Family:
    def __init__(self, error=None):
        self.error = error

    def get_members(self):
        if self.error:
            raise self.error
        return [{"id": A, "first_name": "Lina", "role": "User", "supervised": True}]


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


def test_the_family_is_offered_and_a_choice_works_at_once(api):
    assert api.get("/admin/links").json() == {"links": {}, "accounts": [{"id": A, "name": "Lina", "child": True}]}
    assert api.put("/admin/links/child1", json={"account_id": A}).json() == {"child1": A}
    assert settings.child("child1").member_id == A
    assert api.put("/admin/links/child1", json={"account_id": None}).json() == {}


def test_without_a_sign_in_the_links_still_show(api):
    api.put("/admin/links/child1", json={"account_id": A})
    app.dependency_overrides[get_client] = lambda: Family(FamilySafetyError("no"))
    assert api.get("/admin/links").json() == {"links": {"child1": A}, "accounts": None}


@pytest.mark.parametrize("account", [A, "kid@example.test"])
def test_one_account_is_one_childs(api, account):
    api.put("/admin/links/child1", json={"account_id": A})
    assert api.put("/admin/links/child2", json={"account_id": account}).status_code == 422
    assert settings.child("child2") is None


def test_the_links_are_back_after_a_restart(db):
    child_links.set_link(db, "child1", A)
    settings.set_children([])
    child_links.apply(db)
    assert settings.child("child1").member_id == A


def test_no_change_while_a_raised_day_waits_to_be_put_back(api, db):
    child_links.set_link(db, "child1", A)
    db.add(RaisedDay(child_id="child1", day="2026-12-23", original_minutes=60, written="75"))
    db.commit()
    assert api.put("/admin/links/child1", json={"account_id": B}).status_code == 422
    assert settings.child("child1").member_id == A


def test_the_kiosk_learns_who_is_linked_without_an_outside_call(api, db):
    app.dependency_overrides[get_client] = lambda: pytest.fail("no outside call")
    child_links.set_link(db, "child1", A)
    assert api.get("/people/child1/linked").json() == {"linked": True}
    assert api.get("/people/child2/linked").json() == {"linked": False}
