"""Minutes played per day, saved every day by the module itself (ADR-0064, step 1)."""

from datetime import date

from app.core.config import SteamChildConfig
from app.models import DailyBaseline
from app.services.baselines import played_days, record_baselines
from tests.conftest import CHILD, use_children
from tests.test_playtime import api, steam  # noqa: F401 - fixtures

OTHER = "76561190000000003"


def test_record_baselines_saves_each_childs_total_once_a_day(db, monkeypatch):
    use_children(monkeypatch, SteamChildConfig(id="child1", steamid=CHILD), SteamChildConfig(id="child2", steamid=OTHER))
    assert record_baselines(db, {CHILD: 6_000, OTHER: 100}, "2026-12-20") == 2
    # Later the same day: the morning's total stays the baseline.
    assert record_baselines(db, {CHILD: 9_000, OTHER: 500}, "2026-12-20") == 0
    assert db.get(DailyBaseline, ("child1", "2026-12-20")).total_seconds == 6_000


def test_a_child_steam_did_not_report_gets_no_baseline(db, monkeypatch):
    use_children(monkeypatch, SteamChildConfig(id="child1", steamid=CHILD))
    assert record_baselines(db, {}, "2026-12-20") == 0
    assert db.get(DailyBaseline, ("child1", "2026-12-20")) is None


def test_played_days_needs_the_day_and_the_next(db):
    for day, total in (("2026-12-17", 1_000), ("2026-12-18", 1_000 + 45 * 60),
                       ("2026-12-20", 9_000), ("2026-12-21", 9_000 + 30 * 60 + 59)):
        db.add(DailyBaseline(child_id="child1", day=day, total_seconds=total))
    db.commit()
    # 19 Dec has no baseline, so neither 18 nor 19 can be worked out; 21 is not over yet.
    assert played_days(db, "child1", date(2026, 12, 1)) == [
        {"day": "2026-12-17", "minutes": 45},
        {"day": "2026-12-20", "minutes": 30},
    ]
    assert played_days(db, "child1", date(2026, 12, 20)) == [{"day": "2026-12-20", "minutes": 30}]


def test_the_days_endpoint_reads_the_baselines(api, db):  # noqa: F811 - fixture
    db.add_all([DailyBaseline(child_id="child1", day="2026-12-13", total_seconds=0),
                DailyBaseline(child_id="child1", day="2026-12-14", total_seconds=3_600)])
    db.commit()
    assert api.get("/people/child1/playtime/days", params={"since": "2026-12-01"}).json() == [
        {"day": "2026-12-13", "minutes": 60}]


def test_the_days_endpoint_refuses_a_child_not_linked_to_steam(api):  # noqa: F811 - fixture
    assert api.get("/people/nobody/playtime/days", params={"since": "2026-12-01"}).status_code == 422
