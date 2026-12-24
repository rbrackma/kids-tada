"""Strict mode (ADR-0010): chosen in Admin for each child, read by the kiosk from /config."""

import pytest

from app.models import ChildConfirmDelay, ConfirmDelaySettings
from app.services.countdowns import super_hero_disabled_child_ids
from tests.integration.test_api_household import api, db  # noqa: F401 - fixtures


def put(api, child, enabled, seconds):  # noqa: F811
    return api.put(f"/admin/household/children/{child}/confirm-delay", json={"enabled": enabled, "seconds": seconds})


def in_admin(api):  # noqa: F811
    return api.get("/admin/household/children").json()["confirm_delays"]


def on_the_kiosk(api):  # noqa: F811
    return {c["id"]: c["confirm_seconds"] for c in api.get("/config").json()["children"]}


@pytest.fixture(autouse=True)
def two_children(api):  # noqa: F811
    for name in ("Lina", "Hugo"):
        api.post("/admin/household/children", json={"name": name, "color": "#112233"})


def test_off_at_the_start(api):  # noqa: F811
    assert in_admin(api) == {c: {"enabled": False, "seconds": 30} for c in ("child1", "child2")}
    assert on_the_kiosk(api) == {"child1": 0, "child2": 0}


def test_each_child_has_their_own_and_off_keeps_the_number(api):  # noqa: F811
    assert put(api, "child1", True, 10).status_code == 204
    assert on_the_kiosk(api) == {"child1": 10, "child2": 0}
    put(api, "child2", True, 60)
    put(api, "child1", False, 10)
    assert on_the_kiosk(api) == {"child1": 0, "child2": 60}
    assert in_admin(api)["child1"] == {"enabled": False, "seconds": 10}


def test_what_the_household_had_goes_on_until_a_child_gets_their_own(api, db):  # noqa: F811
    db.query(ChildConfirmDelay).delete()  # children from before each had their own
    db.add(ConfirmDelaySettings(id="global", enabled=True, seconds=15))
    db.commit()
    assert on_the_kiosk(api) == {"child1": 15, "child2": 15}
    put(api, "child1", False, 15)
    assert on_the_kiosk(api) == {"child1": 0, "child2": 15}


def test_a_new_child_starts_without_it_on_the_main_screen_and_with_superheroes(api, db):  # noqa: F811
    db.add(ConfirmDelaySettings(id="global", enabled=True, seconds=15))
    db.commit()
    new = api.post("/admin/household/children", json={"name": "Jade", "color": "#112233"}).json()["id"]
    assert in_admin(api)[new] == {"enabled": False, "seconds": 30}
    assert on_the_kiosk(api)[new] == 0
    assert new not in api.get("/admin/household/children").json()["hidden_from_main_screen"]
    assert new not in super_hero_disabled_child_ids(db)


def test_a_number_that_makes_no_sense_or_an_unknown_child_is_refused(api):  # noqa: F811
    for seconds in (0, -5, 2, 301):
        assert put(api, "child1", True, seconds).status_code == 422
    assert put(api, "nobody", True, 10).status_code == 404
    assert on_the_kiosk(api) == {"child1": 0, "child2": 0}
