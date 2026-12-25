"""Admin's view of a child's Steam playtime: hours masks, the weekly schedule, today."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.api import playtime as playtime_module
from app.api.deps import get_client
from app.core.config import SteamChildConfig
from app.main import app
from app.services.pause import pause
from app.services.steam_client import (
    ALL_DAY_MASK,
    PlaytimeDay,
    hours_from_mask,
    mask_from_hours,
    parse_playtime,
    with_temporary,
    with_weekly,
)
from tests.conftest import CHILD, use_children
from tests.fakes import OTHER_SETTING, FakeSteam

MONDAY_5PM_UTC = datetime(2026, 12, 14, 16, 0, tzinfo=UTC)


# ─── hours ───────────────────────────────────────────────────────────────────


def test_hours_use_steams_own_words():
    assert hours_from_mask(ALL_DAY_MASK) == {"mode": "all"}
    assert hours_from_mask(0) == {"mode": "none"}  # Steam's "None": can't play that day
    assert hours_from_mask(mask_from_hours({"mode": "range", "from": "08:30", "to": "20:00"})) == {
        "mode": "range", "from": "08:30", "to": "20:00"}
    two = mask_from_hours({"mode": "range", "from": "08:00", "to": "09:00"}) | (1 << 40)
    assert hours_from_mask(two) == {"mode": "custom", "ranges": [["08:00", "09:00"], ["20:00", "20:30"]]}
    assert mask_from_hours({"mode": "range", "from": "00:00", "to": "24:00"}) == ALL_DAY_MASK


@pytest.mark.parametrize("bad", [
    {"mode": "range", "from": "20:00", "to": "08:00"},
    {"mode": "range", "from": "08:15", "to": "09:00"},
    {"mode": "sometimes"},
])
def test_bad_hours_are_refused(bad):
    with pytest.raises(ValueError):
        mask_from_hours(bad)


# ─── API ─────────────────────────────────────────────────────────────────────


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return MONDAY_5PM_UTC.astimezone(tz) if tz else MONDAY_5PM_UTC


@pytest.fixture
def steam():
    per_day = [120] * 7
    fake = FakeSteam(per_day=per_day)
    return fake


@pytest.fixture
def api(db, steam, monkeypatch):
    use_children(monkeypatch, SteamChildConfig(id="child1", steamid=CHILD))
    monkeypatch.setattr(playtime_module.settings, "steam_timezone", "Europe/Paris")
    monkeypatch.setattr(playtime_module, "datetime", Clock)
    from app.db.session import get_db

    app.dependency_overrides[get_client] = lambda: steam
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def week(minutes=120, hours=None):
    return [{"minutes": minutes, "hours": hours or {"mode": "keep"}} for _ in range(7)]


def test_get_schedule(api):
    body = api.get("/people/child1/schedule").json()
    assert body["limits_on"] is True
    assert body["days"][1] == {"day": 1, "minutes": 120, "hours": {"mode": "all"}}
    assert body["today"] == {"day": 1, "minutes": 120, "hours": {"mode": "all"}, "playable": True, "extra": None}


def test_put_schedule_changes_days_and_keeps_everything_else(api, steam):
    days = week()
    days[3] = {"minutes": 60, "hours": {"mode": "range", "from": "14:00", "to": "18:30"}}
    days[0] = {"minutes": None, "hours": {"mode": "none"}}
    body = api.put("/people/child1/schedule", json={"limits_on": True, "days": days}).json()
    assert body["days"][3] == {"day": 3, "minutes": 60, "hours": {"mode": "range", "from": "14:00", "to": "18:30"}}
    assert body["days"][0] == {"day": 0, "minutes": None, "hours": {"mode": "none"}}
    assert body["days"][1]["hours"] == {"mode": "all"}  # "keep" left it alone
    assert OTHER_SETTING in steam.fields


def between(start, end):
    return {"mode": "range", "from": start, "to": end}


def test_a_new_week_counts_today_too_when_extra_time_is_running(api, steam):
    """The one-day override keeps its own hours: they stayed the old ones until midnight."""
    put = lambda **day: api.put("/people/child1/schedule", json={"limits_on": True, "days": week(**day)}).json()
    put(hours=between("16:30", "18:00"))
    api.put("/people/child1/today", json={"minutes": 150})  # 30 more than the day's 120

    body = put(hours=between("08:30", "20:00"))
    assert body["today"]["hours"] == between("08:30", "20:00")
    assert body["today"]["minutes"] == 150 and body["today"]["extra"]["until"].startswith("2026-12-15T00:00")
    kiosk = api.get("/people/child1/today").json()
    assert kiosk["hours"] == between("08:30", "20:00") and kiosk["limit_minutes"] == 150

    assert put(minutes=60)["today"]["minutes"] == 90  # the 30 extra stay, on top of the new limit
    assert put(minutes=None)["today"]["minutes"] is None
    assert put(minutes=45)["today"]["minutes"] == 45
    assert put(minutes=45, hours={"mode": "none"})["today"]["playable"] is False
    assert OTHER_SETTING in steam.fields


def test_an_override_left_with_old_hours_is_put_right_by_the_next_save(api, steam):
    api.put("/people/child1/schedule", json={"limits_on": True, "days": week(hours=between("16:30", "18:00"))})
    api.put("/people/child1/today", json={"minutes": 150})
    current = parse_playtime(steam.fields)  # as before this was fixed: the week changed alone
    steam.fields = with_weekly(current, True, [PlaytimeDay(mask_from_hours(between("08:30", "20:00")), 120)] * 7)
    assert api.get("/people/child1/schedule").json()["today"]["hours"] == between("16:30", "18:00")
    days = week()
    days[4]["minutes"] = 60  # another day
    body = api.put("/people/child1/schedule", json={"limits_on": True, "days": days}).json()
    assert body["today"]["hours"] == between("08:30", "20:00") and body["today"]["minutes"] == 150


def test_hours_opened_for_today_alone_stay_open(api, steam):
    api.put("/people/child1/schedule", json={"limits_on": True, "days": week(hours=between("08:00", "10:00"))})
    current = parse_playtime(steam.fields)
    steam.fields = with_temporary(current, 150, ALL_DAY_MASK, datetime(2026, 12, 14, 23, 0, tzinfo=UTC))
    days = week()
    days[4]["minutes"] = 60  # another day
    body = api.put("/people/child1/schedule", json={"limits_on": True, "days": days}).json()
    assert body["today"]["hours"] == {"mode": "all"} and body["today"]["minutes"] == 150


def test_a_week_without_extra_time_writes_no_override(api, steam):
    api.put("/people/child1/schedule", json={"limits_on": True, "days": week(hours=between("08:30", "20:00"))})
    assert parse_playtime(steam.fields).temporary is None


def test_turning_limits_off(api):
    assert api.put("/people/child1/schedule", json={"limits_on": False, "days": week()}).json()["limits_on"] is False


def test_put_schedule_validation(api):
    assert api.put("/people/child1/schedule", json={"limits_on": True, "days": week()[:6]}).status_code == 422
    assert api.put("/people/child1/schedule", json={"limits_on": True, "days": week(minutes=2000)}).status_code == 422
    bad = week(hours={"mode": "range", "from": "20:00", "to": "08:00"})
    assert api.put("/people/child1/schedule", json={"limits_on": True, "days": bad}).status_code == 422
    assert api.get("/people/nobody/schedule").status_code == 422


def test_a_write_steam_ignores_is_a_502(api, steam):
    steam.ignore_writes = True
    assert api.put("/people/child1/schedule", json={"limits_on": False, "days": week()}).status_code == 502


def test_today_extra_time_then_removed(api):
    body = api.put("/people/child1/today", json={"minutes": 150}).json()
    assert body["today"]["minutes"] == 150 and body["today"]["extra"]["minutes"] == 150
    assert body["days"][1]["minutes"] == 120  # the weekly schedule is untouched
    body = api.put("/people/child1/today", json={"minutes": None}).json()
    assert body["today"]["minutes"] == 120 and body["today"]["extra"] is None


def test_a_day_with_no_allowed_hours_is_not_playable(api):
    days = week()
    days[1] = {"minutes": 120, "hours": {"mode": "none"}}
    api.put("/people/child1/schedule", json={"limits_on": True, "days": days})
    assert api.get("/people/child1/schedule").json()["today"]["playable"] is False


def test_a_zero_limit_is_zero_not_unlimited(api):
    """0 min = the child plays only what they earn (the household's default)."""
    body = api.put("/people/child1/schedule", json={"limits_on": True, "days": week(minutes=0)}).json()
    assert [d["minutes"] for d in body["days"]] == [0] * 7
    assert body["today"]["minutes"] == 0 and body["today"]["playable"] is True



def test_today_estimates_played_minutes_from_the_first_total_of_the_day(api, steam):
    steam.totals = {CHILD: 10_000}
    first = api.get("/people/child1/today").json()
    assert first["played_minutes"] == 0 and first["limit_minutes"] == 120 and first["remaining_minutes"] == 120
    assert first["hours"] == {"mode": "all"} and first["played_is_estimate"] is True
    steam.totals = {CHILD: 10_000 + 25 * 60}
    pause.forget()  # a minute later
    later = api.get("/people/child1/today").json()
    assert (later["played_minutes"], later["remaining_minutes"]) == (25, 95)


def test_today_still_shows_the_limit_when_the_summary_fails(api, steam):
    steam.totals = None
    body = api.get("/people/child1/today").json()
    assert body["limit_minutes"] == 120 and body["played_minutes"] is None and body["remaining_minutes"] is None
