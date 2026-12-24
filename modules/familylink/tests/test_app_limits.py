"""The apps and their limits in Admin (ADR-0082): what is read, what is written, and what happens to
the time a finished list gave for today. Never a real call to Google."""

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api import app_limits as module
from app.api.deps import get_client
from app.core.config import FamilyLinkChildConfig, Settings
from app.db.session import get_db
from app.main import app
from app.models import Grant
from app.services.familylink_client import FamilyLinkAuthError, parse_app_limits
from app.services.grants import grant_reward, restore_due_grants
from app.services.pause import pause

CHILD = FamilyLinkChildConfig(id="child1", person_id="person-1")
TODAY = date(2026, 12, 24)


class FakeGoogle:
    def __init__(self):
        self.limits = {"game": 30, "video": None}
        self.ignore_writes = False
        self.reads = 0
        self.writes = []

    def get_apps_and_usage(self, person):
        self.reads += 1
        return {"apps": [
            *({"packageName": p, "title": p.title(), "supervisionSetting": {} if m is None else {"usageLimit": {"dailyUsageLimitMins": m, "enabled": True}}}
              for p, m in self.limits.items()),
            {"packageName": "chat", "title": "Chat", "supervisionSetting": {"hidden": True}},
            {"packageName": "phone", "title": "Phone", "supervisionSetting": {"alwaysAllowedAppInfo": {"x": 1}}},
        ]}

    def get_app_usage_limit(self, person, package):
        minutes = self.limits[package]
        return None if minutes is None else {"dailyUsageLimitMins": minutes}

    def set_app_limit(self, person, package, minutes):
        self.writes.append((package, minutes))
        if not self.ignore_writes:
            self.limits[package] = minutes


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def api(db, google, monkeypatch):
    monkeypatch.setattr(Settings, "child", lambda self, i: CHILD if i == "child1" else None)
    monkeypatch.setattr(module, "READ_BACK_DELAYS", (0, 0))
    app.dependency_overrides[get_client] = lambda: google
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def apps(response):
    assert response.status_code == 200, response.text
    return {a["package"]: a for a in response.json()["apps"]}


def reward(db, google, minutes, reward_id="r1"):
    return grant_reward(db, google, reward_id=reward_id, child_id="child1", minutes=minutes, device_label="x", app_package="game")


def after_midnight():
    return datetime.now(UTC).replace(tzinfo=None) + timedelta(days=2)


def test_parsing_googles_answer():
    def used(package, usage, day):
        return {"appId": {"androidAppPackageName": package}, "usage": usage, "date": {"year": 2026, "month": 12, "day": day}}

    parsed = parse_app_limits({
        "apps": [
            {"packageName": "b", "title": "Blocks", "iconUrl": "https://icons.test/b", "supervisionSetting": {"usageLimit": {"dailyUsageLimitMins": 30, "enabled": True}}},
            {"packageName": "a", "title": "atlas", "iconUrl": "javascript:x", "supervisionSetting": {"usageLimit": {"dailyUsageLimitMins": 30, "enabled": False}}},
            {"title": "no package"},
        ],
        "appUsageSessions": [used("b", "600.5s", 24), used("b", "300s", 24), used("b", "9000s", 23), used("a", "?", 24)],
    }, TODAY)
    assert parsed == [
        {"package": "a", "label": "atlas", "icon": None, "state": "free", "minutes": None, "used": None},
        {"package": "b", "label": "Blocks", "icon": "https://icons.test/b", "state": "limited", "minutes": 30, "used": 15},
    ]
    assert parse_app_limits({}, TODAY) == []


def test_the_list_says_what_each_app_may_do_and_asks_google_once(api, google):
    found = apps(api.get("/people/child1/apps"))
    assert {p: a["state"] for p, a in found.items()} == {"game": "limited", "video": "free", "chat": "blocked", "phone": "always"}
    api.get("/people/child1/apps")
    assert google.reads == 1  # ADR-0081


def test_limits_are_set_and_taken_away(api, google):
    body = {"limits": [{"package": "game", "minutes": None}, {"package": "video", "minutes": 45}]}
    found = apps(api.put("/people/child1/apps", json=body))
    assert google.writes == [("game", None), ("video", 45)]
    assert found["game"]["state"] == "free" and found["video"]["minutes"] == 45


@pytest.mark.parametrize("package", ["chat", "phone", "unknown"])
def test_a_blocked_or_always_allowed_app_is_left_alone(api, google, package):
    r = api.put("/people/child1/apps", json={"limits": [{"package": "game", "minutes": 60}, {"package": package, "minutes": 30}]})
    assert (r.status_code, r.headers["X-Error-Code"]) == (422, "app_not_limitable")
    assert google.writes == []


@pytest.mark.parametrize("minutes", [0, -5, 1441])
def test_bad_minutes_are_refused(api, minutes):
    assert api.put("/people/child1/apps", json={"limits": [{"package": "game", "minutes": minutes}]}).status_code == 422


def test_time_earned_today_is_shown_apart(api, db, google):
    reward(db, google, 15)
    game = apps(api.get("/people/child1/apps"))["game"]
    assert (google.limits["game"], game["minutes"], game["extra"]) == (45, 30, 15)


def test_a_new_limit_keeps_todays_earned_time_and_stays_after_midnight(api, db, google):
    reward(db, google, 15)
    game = apps(api.put("/people/child1/apps", json={"limits": [{"package": "game", "minutes": 60}]}))["game"]
    assert (google.limits["game"], game["minutes"], game["extra"]) == (75, 60, 15)
    restore_due_grants(db, google, now=after_midnight())
    assert google.limits["game"] == 60


def test_two_rewards_on_one_app_end_at_its_own_limit(db, google, monkeypatch):
    monkeypatch.setattr(Settings, "child", lambda self, i: CHILD)
    # Ids against the order they were given in: the order must come from the time.
    reward(db, google, 15, "z-first")
    reward(db, google, 20, "a-second")
    assert google.limits["game"] == 65
    restore_due_grants(db, google, now=after_midnight())
    assert google.limits["game"] == 30
    assert all(g.restored_at for g in db.query(Grant))


def test_a_change_google_ignores_is_a_502(api, google):
    google.ignore_writes = True
    r = api.put("/people/child1/apps", json={"limits": [{"package": "game", "minutes": 60}]})
    assert (r.status_code, r.headers["X-Error-Code"]) == (502, "not_shown")


def test_failures_carry_a_code_for_admin(api, google):
    assert api.get("/people/nobody/apps").headers["X-Error-Code"] == "not_linked"
    pause.forget()
    google.get_apps_and_usage = lambda person: (_ for _ in ()).throw(FamilyLinkAuthError("expired"))
    r = api.get("/people/child1/apps")
    assert (r.status_code, r.headers["X-Error-Code"]) == (502, "signed_out")
