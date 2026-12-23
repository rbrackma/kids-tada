"""Strict mode (ADR-0010): chosen in Admin, read by the kiosk from /config."""

from tests.integration.test_api_household import api, db  # noqa: F401 - fixtures

URL = "/admin/confirm-delay"


def kiosk_seconds(api):  # noqa: F811
    return api.get("/config").json()["confirm_seconds"]


def test_off_at_the_start(api):  # noqa: F811
    assert api.get(URL).json() == {"enabled": False, "seconds": 30}
    assert kiosk_seconds(api) == 0


def test_the_kiosk_gets_the_chosen_seconds_and_off_keeps_the_number(api):  # noqa: F811
    api.put(URL, json={"enabled": True, "seconds": 10})
    assert kiosk_seconds(api) == 10
    api.put(URL, json={"enabled": False, "seconds": 10})
    assert kiosk_seconds(api) == 0
    assert api.get(URL).json() == {"enabled": False, "seconds": 10}


def test_a_number_that_makes_no_sense_is_refused(api):  # noqa: F811
    for seconds in (0, -5, 2, 301):
        assert api.put(URL, json={"enabled": True, "seconds": seconds}).status_code == 422
    assert kiosk_seconds(api) == 0
