"""A child's Windows apps, in the shapes a real family's answer had (ADR-0082, step 3)."""

import pytest

from app.services.apps import parse_apps
from app.services.familysafety_client import DAYS, FamilySafetyError

HOUR = 3_600_000


def entry(name, block="NotBlocked", policy=None, **more):
    return {"appId": f"x:{name}", "displayName": name, "blockState": block, "iconUrl": "https://pictures.example/a.png",
            "isLegacyBlocked": False, "policy": policy, "usage": None, **more}


def rule(hours=None, **more):
    def day(h):
        return None if h is None else {"allowance": h * HOUR, "intervalsEnabled": True, "intervals": []}

    hours = hours if isinstance(hours, list) else [hours] * 7
    return {"enabled": True, "blocked": False, "displayName": None, **{d: day(h) for d, h in zip(DAYS, hours, strict=True)}, **more}


def read(*entries):
    return {a["label"]: a for a in parse_apps({"appActivity": list(entries)})}


def test_limited_blocked_and_free():
    apps = read(entry("Zebra"), entry("chess", policy=rule(2)), entry("Maze", "BlockedAlways", rule()), entry("Paint", "None", rule()))
    assert list(apps) == ["chess", "Maze", "Paint", "Zebra"]
    assert {n: a["state"] for n, a in apps.items()} == {"chess": "limited", "Maze": "blocked", "Paint": "free", "Zebra": "free"}
    assert apps["chess"]["days"] == [120] * 7 and apps["chess"]["hours"] is False and apps["Maze"]["days"] is None


def test_each_day_its_own_limit_and_a_whole_day_is_none():
    assert read(entry("a", policy=rule([3, 1, 1, 1, 1, 24, None])))["a"]["days"] == [180, 60, 60, 60, 60, None, None]
    assert read(entry("a", policy=rule(24)))["a"]["state"] == "free"
    assert read(entry("a", policy=rule(0)))["a"] | {"id": ""} == {
        "id": "", "label": "a", "icon": "https://pictures.example/a.png", "state": "limited", "days": [0] * 7, "hours": False}


def test_a_rule_switched_off_limits_nothing():
    assert read(entry("a", policy=rule(1, enabled=False)))["a"]["state"] == "free"


def test_time_used_up_is_not_a_parents_block():
    assert read(entry("a", "BlockedByLimit", rule(1)))["a"]["state"] == "limited"
    assert read(entry("a", "BlockedSomehow"))["a"]["state"] == "blocked"


def test_hours_are_told():
    day = {"allowance": 24 * HOUR, "intervalsEnabled": True, "intervals": [{"start": "07:00:00", "end": "22:00:00"}]}
    app = read(entry("a", policy=rule(monday=day)))["a"]
    assert (app["state"], app["hours"]) == ("limited", True)
    whole = {**day, "intervals": [{"start": "00:00:00", "end": "1.00:00:00"}]}
    assert read(entry("a", policy=rule(monday=whole)))["a"]["state"] == "free"


def test_a_limit_that_cannot_be_read_is_not_no_limit():
    app = read(entry("a", policy=rule(monday={"allowance": "?"})))["a"]
    assert (app["state"], app["days"]) == ("limited", None)


def test_names_and_pictures():
    apps = read({"appId": "win32:tool.exe", "iconUrl": "http://plain.example/a.png"}, {"displayName": "no id"},
                {"appId": "appx:q", "policy": {"displayName": "From the rule"}})
    assert set(apps) == {"tool.exe", "From the rule"} and apps["tool.exe"]["icon"] is None


@pytest.mark.parametrize("answer", [None, {}, {"appActivity": None}])
def test_no_list_is_an_error_not_an_empty_list(answer):
    with pytest.raises(FamilySafetyError):
        parse_apps(answer)
