"""The weekly schedule: parsing Google's JSON, the stored last-known copy, and writes
that only count once a re-read shows them."""

import pytest
from fastapi.testclient import TestClient

from app.api import schedule as schedule_module
from app.api.deps import get_client
from app.core.config import FamilyLinkChildConfig, Settings
from app.db.session import get_db
from app.services.familylink_client import (
    WEEKDAYS,
    FamilyLinkAuthError,
    parse_time_limits,
)
from app.services.pause import pause

CHILD = FamilyLinkChildConfig(id="child1", person_id="person-1")


def google_time_limits(minutes=20, limits_on=True, bed=None):
    """The shape GET timeLimit returns (checked against a real account), ids made up."""
    return {
        "apiHeader": {"serverTimestampMillis": "1"},
        "timeLimit": {
            "timeWindowLimit": {
                "state": "timeLimitOn",
                "entries": [
                    {"id": f"bed-{d}", "effectiveDay": d, "state": "timeLimitOn",
                     "startsAt": _hm_obj((bed or {}).get(d, ("21:40", "06:30"))[0]),
                     "endsAt": _hm_obj((bed or {}).get(d, ("21:40", "06:30"))[1])}
                    for d in WEEKDAYS
                ],
                "timeWindowType": "bedtime",
            },
            "timeUsageLimits": [{
                "state": "timeLimitOn" if limits_on else "timeLimitOff",
                "resetsAt": {"hour": 6, "minute": 0},
                "entries": [
                    {"id": f"CAEQ{i}", "effectiveDay": d, "state": "timeLimitOn",
                     "usageQuotaMins": minutes[i] if isinstance(minutes, list) else minutes}
                    for i, d in enumerate(WEEKDAYS)
                ],
            }],
        },
    }


def _hm_obj(text):
    h, m = text.split(":")
    return {"hour": int(h), "minute": int(m)}


class FakeGoogle:
    """Applies writes to its own state, like Google -- unless told to ignore them, as
    Google does for a write with a wrong day id (HTTP 200, no effect)."""

    def __init__(self, minutes=20, limits_on=True, ignore_writes=False, down=False):
        self.minutes = [minutes] * 7
        self.bed = {}  # day -> ("HH:MM", "HH:MM")
        self.limits_on = limits_on
        self.ignore_writes = ignore_writes
        self.down = down
        self.writes = []

    def get_time_limits(self, person_id):
        if self.down:
            raise FamilyLinkAuthError("expired")
        return parse_time_limits(google_time_limits(list(self.minutes), self.limits_on, dict(self.bed)))

    def set_daily_limit(self, person_id, slot, minutes, limits_on=True):
        self.writes.append(("day", slot, minutes, limits_on))
        if not self.ignore_writes:
            self.minutes[int(slot.removeprefix("CAEQ"))] = minutes

    def set_bedtime(self, person_id, slot, start, end):
        self.writes.append(("bedtime", slot, start, end))
        if not self.ignore_writes:
            self.bed[slot.removeprefix("bed-")] = (start, end)

    def set_daily_limits_enabled(self, person_id, on):
        self.writes.append(("enabled", on))
        if not self.ignore_writes:
            self.limits_on = on


# ─── parsing ─────────────────────────────────────────────────────────────────


def test_parses_the_week_monday_first_with_slots_and_bedtime():
    s = parse_time_limits(google_time_limits(minutes=[10, 20, 30, 40, 50, 60, 70]))
    assert s["limits_on"] is True and s["resets_at"] == "06:00"
    assert [(d["day"], d["minutes"], d["slot"]) for d in s["days"]][:2] == [("monday", 10, "CAEQ0"), ("tuesday", 20, "CAEQ1")]
    assert s["days"][0]["bedtime"] == {"on": True, "from": "21:40", "to": "06:30", "slot": "bed-monday"}


def test_a_missing_part_degrades_to_none_instead_of_failing():
    s = parse_time_limits({"timeLimit": {}})
    assert s["days"][0] == {"day": "monday", "slot": None, "limited": None, "minutes": None, "bedtime": None, "school": None}


# ─── API ─────────────────────────────────────────────────────────────────────


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def api(db, google, monkeypatch):
    from app import main

    monkeypatch.setattr(Settings, "child", lambda self, cid: CHILD if cid == "child1" else None)
    monkeypatch.setattr(Settings, "children", property(lambda self: [CHILD]))
    monkeypatch.setattr(schedule_module, "READ_BACK_DELAYS", (0, 0, 0))
    main.app.dependency_overrides[get_db] = lambda: db
    main.app.dependency_overrides[get_client] = lambda: google
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def test_get_is_live_and_stored(api):
    body = api.get("/people/child1/schedule").json()
    assert body["source"] == "live" and body["error"] is None and body["days"][0]["minutes"] == 20


def test_when_google_is_unreachable_the_last_known_schedule_is_shown(api, google):
    api.get("/people/child1/schedule")  # stores it
    google.down = True
    pause.forget()  # a minute later
    body = api.get("/people/child1/schedule").json()
    assert body["source"] == "cache" and "expirée" in body["error"] and body["days"][0]["minutes"] == 20
    assert body["error_code"] == "sign_in_expired"


def test_nothing_stored_and_google_down_is_a_502(api, google):
    google.down = True
    assert api.get("/people/child1/schedule").status_code == 502


def test_put_writes_only_the_changed_days(api, google):
    body = api.put("/people/child1/schedule", json={"limits_on": True, "days": [
        {"day": "monday", "minutes": 20}, {"day": "saturday", "minutes": 0}]}).json()
    assert google.writes == [("day", "CAEQ5", 0, True)]
    assert body["days"][5]["minutes"] == 0 and body["source"] == "live"


def test_turning_the_daily_limit_off(api, google):
    api.put("/people/child1/schedule", json={"limits_on": False, "days": []})
    assert google.writes == [("enabled", False)]


def test_a_write_google_ignores_is_a_502(api, google):
    google.ignore_writes = True
    response = api.put("/people/child1/schedule", json={"limits_on": True, "days": [{"day": "monday", "minutes": 45}]})
    assert response.status_code == 502 and "rien n'a changé" in response.json()["detail"]


def test_bad_input(api):
    assert api.put("/people/child1/schedule", json={"limits_on": True, "days": [{"day": "monday", "minutes": 2000}]}).status_code == 422
    assert api.put("/people/child1/schedule", json={"limits_on": True, "days": [{"day": "funday", "minutes": 5}]}).status_code == 422
    assert api.get("/people/nobody/schedule").status_code == 422


# ─── today (the kiosk card) ──────────────────────────────────────────────────


def test_parses_todays_applied_limits():
    from app.services.familylink_client import parse_applied_time_limits

    today = parse_applied_time_limits({"appliedTimeLimits": [{
        "currentUsageLimitEntry": {"state": "timeLimitOn", "usageQuotaMins": 130},
        "currentWindowLimitEntry": {"state": "timeLimitOn", "startsAt": {"hour": 21, "minute": 40}, "endsAt": {"hour": 6, "minute": 30}},
        "currentUsageUsedMillis": "7796363", "currentUsageRemainingMillis": "3637", "isLocked": True,
    }]})
    assert today == {"limited": True, "limit_minutes": 130, "used_minutes": 129, "remaining_minutes": 0,
                     "locked": True, "bedtime": {"from": "21:40", "to": "06:30"}, "school": None}
    assert parse_applied_time_limits({})["limit_minutes"] is None



def test_bedtime_and_school_time_in_the_same_list_are_told_apart():
    """A real account had both: bedtime (downtimeMode, CAEQ ids) and school time
    (schooltimeMode, CAMQ ids) in timeWindowLimit -- the school entry used to overwrite
    the bedtime, showing "coucher 08:00 -> 15:00"."""
    def entry(i, day, mode, start, end, state="timeLimitOn"):
        return {"id": f"{'CAEQ' if mode == 'bed' else 'CAMQ'}{i}", "effectiveDay": day, "state": state,
                "supervisionModeId": mode, "startsAt": {"hour": start[0], "minute": start[1]},
                "endsAt": {"hour": end[0], "minute": end[1]}}
    data = google_time_limits()
    data["timeLimit"]["supervisionModes"] = [{"id": "bed", "type": "downtimeMode"}, {"id": "school", "type": "schooltimeMode"}]
    data["timeLimit"]["timeWindowLimit"]["entries"] = (
        [entry(i, d, "bed", (19, 30), (8, 30)) for i, d in enumerate(WEEKDAYS)]
        + [entry(i, d, "school", (8, 0), (15, 0), "timeLimitOn" if i < 5 else "timeLimitOff") for i, d in enumerate(WEEKDAYS)]
    )
    s = parse_time_limits(data)
    assert s["days"][0]["bedtime"] == {"on": True, "from": "19:30", "to": "08:30", "slot": "CAEQ0"}
    assert s["days"][0]["school"] == {"on": True, "from": "08:00", "to": "15:00", "slot": "CAMQ0"}
    assert s["days"][6]["school"]["on"] is False  # sunday: no school time


def test_today_during_school_hours_is_school_not_bedtime():
    from app.services.familylink_client import parse_applied_time_limits

    today = parse_applied_time_limits({"appliedTimeLimits": [{
        "currentUsageLimitEntry": {"state": "timeLimitOn", "usageQuotaMins": 0},
        "currentWindowLimitEntry": {"id": "CAMQAS", "state": "timeLimitOn", "startsAt": {"hour": 8}, "endsAt": {"hour": 15}},
    }]})
    assert today["bedtime"] is None and today["school"] == {"from": "08:00", "to": "15:00"}



# ─── bedtime editing ─────────────────────────────────────────────────────────


def test_put_changes_one_days_bedtime_and_reads_it_back(api, google):
    body = api.put("/people/child1/schedule", json={"limits_on": True, "days": [
        {"day": "friday", "bedtime": {"from": "22:30", "to": "07:00"}},
        {"day": "monday", "bedtime": {"from": "21:40", "to": "06:30"}},  # unchanged: not written
    ]}).json()
    assert google.writes == [("bedtime", "bed-friday", "22:30", "07:00")]
    assert body["days"][4]["bedtime"]["from"] == "22:30" and body["days"][0]["minutes"] == 20  # limits untouched


def test_a_bedtime_google_ignores_is_a_502(api, google):
    google.ignore_writes = True
    r = api.put("/people/child1/schedule", json={"limits_on": True, "days": [{"day": "friday", "bedtime": {"from": "22:30", "to": "07:00"}}]})
    assert r.status_code == 502


def test_bad_bedtime_is_refused(api):
    r = api.put("/people/child1/schedule", json={"limits_on": True, "days": [{"day": "friday", "bedtime": {"from": "25:00", "to": "07:00"}}]})
    assert r.status_code == 422


def test_today_says_when_the_child_can_play(api, google):
    google.get_today = lambda person: {"limited": True, "limit_minutes": 240, "used_minutes": 99, "remaining_minutes": 141,
                                       "locked": False, "bedtime": None, "school": None}
    body = api.get("/people/child1/today").json()
    # Every night 21:40 -> 06:30 (FakeGoogle's default): play from 06:30 to 21:40, whatever the day.
    assert body["hours"] == {"mode": "range", "from": "06:30", "to": "21:40"}
    assert body["remaining_minutes"] == 141


def test_today_falls_back_to_the_stored_schedule_for_the_hours(api, google):
    google.get_today = lambda person: {"limited": False, "limit_minutes": None, "used_minutes": 0, "remaining_minutes": None,
                                       "locked": False, "bedtime": None, "school": None}
    api.get("/people/child1/schedule")  # stores it
    real = google.get_time_limits
    google.get_time_limits = lambda person: (_ for _ in ()).throw(FamilyLinkAuthError("expired"))
    assert api.get("/people/child1/today").json()["hours"]["mode"] == "range"
    google.get_time_limits = real


def test_failures_carry_a_code_for_admin(api, google):
    assert api.get("/people/nobody/schedule").headers["X-Error-Code"] == "not_linked"
    google.get_time_limits = lambda person: (_ for _ in ()).throw(FamilyLinkAuthError("expired"))
    r = api.get("/people/child1/schedule")
    assert (r.status_code, r.headers["X-Error-Code"]) == (502, "signed_out")
