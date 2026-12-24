"""Écran stats (ADR-0088): what is read from the modules, placed in the hours and added up."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.models import UsageCheck, UsageDay, UsageHour
from app.services import usage

PARIS = ZoneInfo("Europe/Paris")
THURSDAY = date(2026, 12, 24)


def at(hour, minute=0, day=THURSDAY):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=PARIS)


class Answer:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    @property
    def is_error(self):
        return self.status_code >= 400

    def json(self):
        return self._body


def apps(day, total=None, **seconds):
    return {"day": day.isoformat(), "total_seconds": sum(seconds.values()) if total is None else total,
            "apps": [{"id": k, "label": k.title(), "icon": None, "seconds": s} for k, s in seconds.items()]}


@pytest.fixture
def modules(monkeypatch):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [ChildConfig("child1", "Lina", "", "#000000", "t.json")])
    monkeypatch.setattr(settings, "timezone", "Europe/Paris")
    for name in ("familylink", "familysafety", "steam"):
        monkeypatch.setattr(settings, f"{name}_provider_url", f"http://{name}:1")
    answers = {"familylink": Answer(422), "familysafety": Answer(422), "steam": Answer(422)}
    calls = []

    def get(url, params=None, timeout=None):
        name = url.split("//")[1].split(":")[0]
        calls.append((name, params["since"]))
        if isinstance(answers[name], Exception):
            raise answers[name]
        return answers[name]
    monkeypatch.setattr(httpx, "get", get)
    return answers, calls


def read(db, modules, now, **days):
    for name, entries in days.items():
        modules[0][name] = Answer(200, {"days": entries})
    usage.read_all(db, now)


def figures(db, period="day", day=THURSDAY, today=THURSDAY):
    return usage.summary(db, "child1", period, day, today)


def test_the_time_between_two_readings_goes_to_its_hour(db, modules):
    read(db, modules, at(16, 45), familylink=[apps(THURSDAY, video=3000)])
    assert db.query(UsageHour).count() == 0  # nobody knows when these were
    read(db, modules, at(17, 5), familylink=[apps(THURSDAY, video=3600, chat=60)])
    seen = figures(db)
    assert {h["hour"]: h["phone"] for h in seen["hours"] if h["phone"]} == {16: 360, 17: 300}
    assert seen["hours"][17]["apps"][0] == {"label": "Video", "seconds": 300}
    assert seen["total_seconds"] == 3660
    assert [(a["label"], a["seconds"]) for a in seen["apps"]] == [("Video", 3600), ("Chat", 60)]


def test_after_a_gap_the_minutes_count_for_the_day_only(db, modules):
    read(db, modules, at(9), familylink=[apps(THURSDAY, video=60)])
    read(db, modules, at(11), familylink=[apps(THURSDAY, video=1860)])
    assert figures(db)["total_seconds"] == 1860
    assert db.query(UsageHour).count() == 0


def test_never_placed_on_another_day_nor_more_than_an_hour_in_an_hour(db, modules):
    yesterday = THURSDAY - timedelta(days=1)
    read(db, modules, at(23, 45, yesterday), familylink=[apps(yesterday, video=60)])
    read(db, modules, at(0, 10), familylink=[apps(yesterday, video=600), apps(THURSDAY, video=5000)])
    rows = db.query(UsageHour).filter(UsageHour.app_id == "video").all()
    # 23:51 to midnight, then midnight to 0:10 (kept in UTC).
    assert sorted((r.hour, r.seconds) for r in rows) == [(datetime(2026, 12, 23, 22), 540), (datetime(2026, 12, 23, 23), 600)]
    assert figures(db, day=yesterday)["total_seconds"] == 600


def test_which_days_are_asked(db, modules):
    _, calls = modules
    asked = lambda: [since for name, since in calls if name == "steam"]
    for now in (at(8), at(8, 15), at(12), at(12, 15), at(0, 0, THURSDAY + timedelta(days=1))):
        read(db, modules, now, steam=[apps(now.date())])
    assert asked() == ["2026-12-18", "2026-12-24", "2026-12-23", "2026-12-24", "2026-12-24"]


def test_a_game_seen_by_steam_and_family_safety_counts_once(db, modules):
    read(db, modules, at(18), familylink=[apps(THURSDAY, video=600)],
         steam=[apps(THURSDAY, portal=3600)], familysafety=[apps(THURSDAY, total=3000, portal=2900, word=100)])
    seen = figures(db)
    assert (seen["phone_seconds"], seen["computer_seconds"], seen["total_seconds"]) == (600, 3600, 4200)
    assert seen["counted_once"] is True
    portal = next(a for a in seen["apps"] if a["label"] == "Portal")
    assert (portal["seconds"], portal["providers"]) == (3600, ["family_safety", "steam"])


def test_an_average_leaves_out_today_and_days_nobody_read(db, modules):
    monday = THURSDAY - timedelta(days=3)
    read(db, modules, at(18), familylink=[apps(monday, video=3600), apps(monday + timedelta(days=1)), apps(THURSDAY, video=60)])
    seen = figures(db, "week")
    assert seen["average_seconds"] == 1800
    assert [d["phone"] for d in seen["days"]] == [3600, 0, None, 60, None, None, None]
    assert seen["previous_average_seconds"] is None
    assert figures(db, "month")["period"]["end"] == date(2026, 12, 31)


def test_a_service_that_stops_answering_is_told_and_loses_nothing(db, modules):
    read(db, modules, at(8), familylink=[apps(THURSDAY, video=60)])
    modules[0]["familylink"] = httpx.ConnectError("down")
    usage.read_all(db, at(8, 15))
    states = {s["id"]: s["state"] for s in figures(db)["services"]}
    assert states == {"family_link": "failed", "family_safety": "not_linked", "steam": "not_linked"}
    assert figures(db)["total_seconds"] == 60
    assert usage._local(db.get(UsageCheck, ("child1", "family_link")).read_at).hour == 8


def test_emptied_figures_dont_come_back(db, modules):
    read(db, modules, at(8), familylink=[apps(THURSDAY - timedelta(days=1), video=60), apps(THURSDAY, video=60)])
    assert usage.empty(db, "child1", THURSDAY) == 4
    before = len(modules[1])
    usage.read_all(db, at(8, 15))
    assert len(modules[1]) == before and db.query(UsageDay).count() == 0
    assert figures(db)["starts_again"] == date(2026, 12, 25)
    friday = THURSDAY + timedelta(days=1)
    read(db, modules, at(8, 0, friday), familylink=[apps(THURSDAY, video=60), apps(friday, video=30)])
    assert modules[1][-3:][0] == ("familylink", "2026-12-25")
    assert {r.day for r in db.query(UsageDay)} == {friday}


def test_the_old_is_forgotten(db, modules):
    read(db, modules, at(8), familylink=[apps(THURSDAY - timedelta(days=5), video=60)])
    usage.forget_the_old(db, THURSDAY + timedelta(days=394))
    assert db.query(UsageDay).count() == 2
    usage.forget_the_old(db, THURSDAY + timedelta(days=396))
    assert db.query(UsageDay).count() == 0


def test_the_addresses(client, db, modules):
    assert client.get("/children/child1/usage?period=month&date=2026-12-24").json()["period"]["start"] == "2026-12-01"
    assert client.get("/children/child9/usage").status_code == 404
    assert client.get("/children/child1/usage?period=year").status_code == 422
    assert client.delete("/children/child1/usage").json() == {"deleted": 0}
    assert client.delete("/children/child9/usage").status_code == 404
