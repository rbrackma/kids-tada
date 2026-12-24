"""The module's web addresses: grant contract, sign-in, and the limits Admin edits."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api import admin, deps, login_page
from app.api.playtime import bad_gateway
from app.core.config import FamilySafetyChildConfig, settings
from app.main import _sign_in_transition, app
from app.services import grants as grants_module
from app.services.familysafety_client import (
    FamilySafetyAuthError,
    FamilySafetyError,
    FamilySafetyNotShown,
    FamilySafetyRefused,
)
from app.services.pause import pause
from tests.conftest import CHILD, PARENT, use_children
from tests.fakes import FakeMicrosoft

BLANK_PAGE = "https://login.live.com/oauth20_desktop.srf?code=good-code"
NOW = datetime(2026, 12, 14, 16, 0, tzinfo=UTC)  # a Monday, 17:00 in Paris
MONDAY = 1


@pytest.fixture
def ms():
    return FakeMicrosoft()


@pytest.fixture
def creds(tmp_path, monkeypatch):
    path = tmp_path / "creds.json"
    monkeypatch.setattr(settings, "familysafety_module_credentials_file", str(path))
    return path


@pytest.fixture
def web(db, ms, creds, monkeypatch):
    use_children(monkeypatch, FamilySafetyChildConfig(id="child1", member_id=CHILD))
    monkeypatch.setattr(settings, "familysafety_timezone", "Europe/Paris")
    real_local = grants_module.local
    monkeypatch.setattr(grants_module, "local", lambda now=None: real_local(now or NOW))
    client = ms.client(creds)
    app.dependency_overrides[deps.get_client] = lambda: client
    monkeypatch.setattr(admin, "new_client", lambda c: type(client)(None, ms, c, sleep=lambda s: None))
    yield TestClient(app)
    app.dependency_overrides.clear()


def _grant(web, **kw):
    return web.post("/grant", json={"reward_id": "1", "child": "child1", "minutes": 15, **kw})


def test_grant(web, ms):
    r = _grant(web, device="PC", app=None, device_id=None, app_package=None)
    assert r.status_code == 200
    assert (r.json()["method"], r.json()["new_minutes"]) == ("daily", 75)


def test_grant_refusals(web, ms):
    assert _grant(web, minutes=0).status_code == 422
    assert _grant(web, child="child9").status_code == 422
    ms.fail[("GET", "schedules")] = [404]
    assert _grant(web).status_code == 502
    ms.overrides = [{"overrideType": "BlockUntil"}]
    r = _grant(web)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "locked_by_parent")


def test_signing_in_saves_a_parents_account(web, ms, creds):
    creds.unlink()
    assert web.get("/admin/status").json()["signed_in"] is False
    assert web.post("/admin/login", json={"address": BLANK_PAGE}).json()["status"] == "done"
    assert creds.exists()
    status = web.get("/admin/status").json()
    assert (status["sign_in_valid"], status["configured_children"]) == (True, ["child1"])


def test_a_childs_sign_in_never_replaces_the_parents(web, ms, creds):
    before = creds.read_text()
    ms.user_id = CHILD
    r = web.post("/admin/login", json={"address": BLANK_PAGE})
    assert (r.status_code, r.json()["status"]) == (200, "refused")
    assert creds.read_text() == before


def test_a_wrong_address_is_a_clear_error(web):
    assert web.post("/admin/login", json={"address": "https://example.test/?code=x"}).status_code == 422
    bad = BLANK_PAGE.replace("good-code", "used-already")
    assert web.post("/admin/login", json={"address": bad}).status_code == 502


def test_the_page_links_to_microsoft(web):
    page = web.get("/admin/login").text
    assert "https://login.live.com/oauth20_authorize.srf?" in page
    assert "%AUTHORIZE_URL%" not in page


def test_family_lists_the_ids_for_env(web):
    assert [(m["id"], m["configured_as"]) for m in web.get("/admin/family").json()] == [(PARENT, None), (CHILD, "child1")]


def test_health_tells_an_expired_sign_in_from_microsofts_trouble(web, ms):
    assert web.get("/health").json()["sign_in_valid"] is True
    ms.fail[("GET", "roster")] = [500, 500]
    pause.forget()  # a minute later
    assert web.get("/health").json()["sign_in_valid"] is None
    ms.access, ms.refresh = "gone", "gone-9"
    pause.forget()  # a minute later
    assert web.get("/health").json()["sign_in_valid"] is False
    assert web.get("/memory").status_code == 200
    assert set(web.get("/disk").json()) == {"databases", "files_bytes", "program_bytes"}  # ADR-0086


def _week(schedule, **changes):
    return {"limits_on": schedule["limits_on"],
            "days": [{"minutes": d["minutes"], "hours": {"mode": "keep"}, **changes.get(str(d["day"]), {})}
                     for d in schedule["days"]]}


def test_the_week_is_read_and_changed(web, ms):
    s = web.get("/people/child1/schedule").json()
    assert (s["limits_on"], len(s["days"]), s["today"]["day"]) == (True, 7, MONDAY)
    assert s["days"][0] == {"day": 0, "minutes": 60, "hours": {"mode": "all"}}
    after = web.put("/people/child1/schedule", json=_week(
        s, **{"0": {"minutes": None}, "3": {"minutes": 90, "hours": {"mode": "range", "from": "14:00", "to": "24:00"}},
              "4": {"hours": {"mode": "none"}}},
    )).json()
    assert after["days"][0]["minutes"] is None
    assert after["days"][3] == {"day": 3, "minutes": 90, "hours": {"mode": "range", "from": "14:00", "to": "24:00"}}
    assert after["days"][4]["hours"] == {"mode": "none"}
    [(_, _, body)] = ms.writes()
    assert set(body["dailyRestrictions"]) == {"sunday", "wednesday", "thursday"}  # only what changed


def test_limits_off(web, ms):
    s = web.get("/people/child1/schedule").json()
    after = web.put("/people/child1/schedule", json={**_week(s), "limits_on": False}).json()
    assert (after["limits_on"], after["today"]["minutes"], ms.enabled) == (False, None, False)


@pytest.mark.parametrize("day", [
    {"minutes": 2000}, {"hours": {"mode": "range", "from": "20:00", "to": "14:00"}},
    {"hours": {"mode": "range", "from": "14:10", "to": "15:00"}}, {"hours": {"mode": "sometimes"}},
])
def test_a_bad_week_writes_nothing(web, ms, day):
    s = web.get("/people/child1/schedule").json()
    assert web.put("/people/child1/schedule", json=_week(s, **{"2": day})).status_code == 422
    assert web.put("/people/child1/schedule", json={"limits_on": True, "days": []}).status_code == 422
    assert ms.writes() == []


def test_saving_the_week_never_makes_todays_extra_permanent(web, ms, db):
    _grant(web)
    s = web.get("/people/child1/schedule").json()
    assert s["days"][MONDAY]["minutes"] == 60  # the normal limit
    assert s["today"]["minutes"] == 75
    assert s["today"]["extra"]["until"].startswith("2026-12-15T00:00:00")
    web.put("/people/child1/schedule", json=_week(s, **{"2": {"minutes": 90}}))
    assert ms.minutes(MONDAY) == 75
    grants_module.restore_due_days(db, ms.client(), NOW + timedelta(hours=8))
    assert (ms.minutes(MONDAY), ms.minutes(2)) == (60, 90)


def test_a_parents_own_value_for_today_stays_after_midnight(web, ms, db):
    _grant(web)
    s = web.get("/people/child1/schedule").json()
    web.put("/people/child1/schedule", json=_week(s, **{str(MONDAY): {"minutes": 30}}))
    db.expire_all()
    grants_module.restore_due_days(db, ms.client(), NOW + timedelta(hours=8))
    assert ms.minutes(MONDAY) == 30


def test_todays_extra_time_added_and_taken_back(web, ms):
    assert web.put("/people/child1/today", json={"minutes": 90}).json()["today"]["minutes"] == 90
    ms.overrides = [{"overrideType": "AllowUntil", "validUntil": (NOW + timedelta(minutes=20)).isoformat()}]
    after = web.put("/people/child1/today", json={"minutes": None}).json()
    assert (after["today"]["minutes"], after["today"]["extra"]) == (60, None)
    assert ms.overrides == []
    assert web.put("/people/child1/today", json={"minutes": 1441}).status_code == 422


def test_the_kiosks_figures(web, ms):
    ms.used_ms = 20 * 60_000
    t = web.get("/people/child1/today").json()
    assert (t["limit_minutes"], t["played_minutes"], t["remaining_minutes"], t["playable"]) == (60, 20, 40, True)
    ms.fail[("GET", "Usage")] = [404]
    pause.forget()  # a minute later
    assert web.get("/people/child1/today").json()["remaining_minutes"] is None
    ms.overrides = [{"overrideType": "BlockUntil"}]
    pause.forget()  # a minute later
    t = web.get("/people/child1/today").json()
    assert (t["locked"], t["remaining_minutes"]) == (True, 0)
    assert web.get("/people/child9/today").status_code == 422


def test_time_left_stops_at_the_end_of_the_allowed_hours(web, ms):
    for day in ms.days.values():
        day["allottedIntervals"] = [{"begin": "14:00:00", "end": "17:10:00"}]
    assert web.get("/people/child1/today").json()["remaining_minutes"] == 10


def test_the_log_only_speaks_when_something_changes():
    assert _sign_in_transition(True, True) is None
    assert "stopped working" in _sign_in_transition(True, False)
    assert "valid" in _sign_in_transition(None, True)


@pytest.mark.parametrize("query, header, words", [
    ("?lang=de", "", "Anmeldung bei Microsoft"),
    ("", "en-GB", "Family Safety sign-in"),
    ("", "", "Connexion Microsoft"),
])
def test_the_sign_in_page_speaks_the_households_language(web, query, header, words):
    page = web.get(f"/admin/login{query}", headers={"Accept-Language": header}).text
    assert words in page and "oauth20_authorize.srf?" in page
    assert re.findall(r"%[A-Za-z_]+%", page) == []


def test_the_page_has_every_text_in_every_language():
    fr, *others = login_page.TEXTS.values()
    assert all(texts.keys() == fr.keys() for texts in others)


def test_failures_carry_a_code_for_admin(web, creds):
    assert _grant(web, child="child9").headers["X-Error-Code"] == "not_linked"
    for error, code in (
        (FamilySafetyAuthError("x"), "signed_out"), (FamilySafetyRefused("x"), "refused"),
        (FamilySafetyNotShown("x"), "not_shown"),
    ):
        assert bad_gateway(error).headers == {"X-Error-Code": code}
    assert bad_gateway(FamilySafetyError("x")).headers is None


def test_the_apps_are_read_and_never_written(web, ms):
    ms.apps = [{"appId": "x:1", "displayName": "Chess", "blockState": "NotBlocked", "policy": None}]
    ms.app_limits_on = False
    body = web.get("/people/child1/apps").json()
    assert body["limits_on"] is False and [a["label"] for a in body["apps"]] == ["Chess"]
    assert ms.writes() == []
    assert web.get("/people/child9/apps").status_code == 422
    pause.forget()
    ms.fail[("GET", "appUsage")] = [403]
    refused = web.get("/people/child1/apps")
    assert (refused.status_code, refused.headers["X-Error-Code"]) == (502, "refused")
