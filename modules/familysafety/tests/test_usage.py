"""Seconds used per app and day, for the backend's stats (ADR-0088), against a fake Microsoft."""

from datetime import timedelta

import pytest

from app.services import grants
from app.services.apps import parse_usage
from app.services.familysafety_client import FamilySafetyError
from tests.test_api import creds, ms, web  # noqa: F401 - fixtures


def reads(ms, what):  # noqa: F811
    return sum(what in path for _, path, _, _ in ms.calls)


def test_only_the_apps_used_and_in_seconds():
    report = {"appActivity": [
        {"appId": "x:game", "displayName": "Game", "usage": 754_000, "iconUrl": "https://icons.test/g"},
        {"appId": "x:none", "displayName": "None", "usage": 0}, {"appId": "x:bare", "usage": 5_000}, {"appId": "x:odd", "usage": None},
    ]}
    assert parse_usage(report) == [
        {"id": "x:bare", "label": "bare", "icon": None, "seconds": 5},
        {"id": "x:game", "label": "Game", "icon": "https://icons.test/g", "seconds": 754}]
    with pytest.raises(FamilySafetyError):
        parse_usage({"error": "no"})


def test_one_day_costs_two_calls_however_many_ask(web, ms):  # noqa: F811
    ms.apps, ms.used_ms = [{"appId": "x:game", "displayName": "Game", "usage": 600_000}], 900_000
    today = grants.local().date()
    for _ in range(3):
        answer = web.get("/people/child1/usage", params={"since": today.isoformat()})
    assert answer.json()["days"] == [{"day": today.isoformat(), "total_seconds": 900,
                                      "apps": [{"id": "x:game", "label": "Game", "icon": None, "seconds": 600}]}]
    assert (reads(ms, "appUsage"), reads(ms, "deviceScreenTimeUsage")) == (1, 1)


def test_never_further_back_than_microsoft_allows(web, ms):  # noqa: F811
    first = web.get("/people/child1/usage", params={"since": "2020-01-01"}).json()["days"][0]["day"]
    assert first == (grants.local().date() - timedelta(days=6)).isoformat()
    assert reads(ms, "appUsage") == 7


def test_refusals(web, ms):  # noqa: F811
    assert web.get("/people/nobody/usage", params={"since": "2026-12-24"}).status_code == 422
    ms.fail[("GET", "deviceScreenTimeUsage")] = [500, 500, 500]
    assert web.get("/people/child1/usage", params={"since": grants.local().date().isoformat()}).status_code == 502
