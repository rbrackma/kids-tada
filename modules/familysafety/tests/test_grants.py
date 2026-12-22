"""Granting: today's limit raised and put back, or a window; and when a parent must decide."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import FamilySafetyChildConfig
from app.models import Grant, RaisedDay
from app.services import grants as grants_module
from app.services.familysafety_client import FamilySafetyError, parse_override
from app.services.grants import NeedsParent, UnknownChildError, grant_reward, restore_due_days
from tests.conftest import CHILD, use_children
from tests.fakes import FakeMicrosoft

NOW = datetime(2026, 12, 14, 16, 0, tzinfo=UTC)  # a Monday, 17:00 in Paris
AFTER_MIDNIGHT = datetime(2026, 12, 14, 23, 30, tzinfo=UTC)  # Tuesday 00:30 in Paris
MONDAY = 1


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    use_children(monkeypatch, FamilySafetyChildConfig(id="child1", member_id=CHILD))
    monkeypatch.setattr(grants_module.settings, "familysafety_timezone", "Europe/Paris")
    monkeypatch.setattr(grants_module.settings, "familysafety_grant_method", "daily")


def grant(db, ms, rid="r1", minutes=15, now=NOW, **kw):
    return grant_reward(db, ms.client(), reward_id=rid, child_id="child1", minutes=minutes, now=now, **kw)


def running(ms, now=NOW):
    return parse_override(ms._overrides(), now)


def lock(ms):
    ms.overrides = [{"overrideType": "BlockUntil", "validUntil": (NOW + timedelta(hours=5)).isoformat()}]


def test_a_reward_raises_today_only_and_midnight_puts_it_back(db):
    ms = FakeMicrosoft(daily=60)
    result = grant(db, ms)
    assert (result.method, result.base_minutes, result.new_minutes) == ("daily", 60, 75)
    assert [ms.minutes(i) for i in range(7)] == [60, 75, 60, 60, 60, 60, 60]
    assert restore_due_days(db, ms.client(), NOW) == 0
    assert restore_due_days(db, ms.client(), AFTER_MIDNIGHT) == 1
    assert ms.minutes(MONDAY) == 60
    assert restore_due_days(db, ms.client(), AFTER_MIDNIGHT) == 0


def test_a_day_with_no_time_of_its_own_gets_what_was_earned(db):
    ms = FakeMicrosoft(daily=0)
    grant(db, ms)
    assert ms.minutes(MONDAY) == 15


def test_two_rewards_add_up_and_go_back_to_the_first_original(db):
    ms = FakeMicrosoft(daily=60)
    grant(db, ms, "r1", 15)
    grant(db, ms, "r2", 30, now=NOW + timedelta(hours=1))
    assert ms.minutes(MONDAY) == 105
    restore_due_days(db, ms.client(), AFTER_MIDNIGHT)
    assert ms.minutes(MONDAY) == 60


def test_the_same_reward_is_never_granted_twice(db):
    ms = FakeMicrosoft()
    grant(db, ms)
    grant(db, ms)
    assert ms.minutes(MONDAY) == 75


def test_a_parents_later_change_wins(db):
    ms = FakeMicrosoft(daily=60)
    grant(db, ms)
    ms.set_minutes(MONDAY, 120)
    restore_due_days(db, ms.client(), AFTER_MIDNIGHT)
    assert ms.minutes(MONDAY) == 120


def test_a_reward_after_a_parents_change_goes_back_to_the_parents_value(db):
    ms = FakeMicrosoft(daily=60)
    grant(db, ms, "r1")
    ms.set_minutes(MONDAY, 120)
    grant(db, ms, "r2")
    assert ms.minutes(MONDAY) == 135
    restore_due_days(db, ms.client(), AFTER_MIDNIGHT)
    assert ms.minutes(MONDAY) == 120


def test_a_crash_right_after_the_write_still_gets_put_back(db):
    """Microsoft applied it but the answer never came: the original was saved first."""
    ms = FakeMicrosoft(daily=60)
    ms.stale_reads = 9
    with pytest.raises(FamilySafetyError):
        # the first read (before the write) isn't stale: there is nothing older to show
        grant(db, ms)
    db.rollback()
    ms.stale_reads = 0
    assert (ms.minutes(MONDAY), db.query(Grant).count()) == (75, 0)
    restore_due_days(db, ms.client(), AFTER_MIDNIGHT)
    assert ms.minutes(MONDAY) == 60


def test_a_failed_second_raise_does_not_strand_the_first(db):
    ms = FakeMicrosoft(daily=60)
    grant(db, ms, "r1")
    ms.fail[("PATCH", "schedules")] = [500]
    with pytest.raises(FamilySafetyError):
        grant(db, ms, "r2")
    db.rollback()
    restore_due_days(db, ms.client(), AFTER_MIDNIGHT)
    assert ms.minutes(MONDAY) == 60


def test_a_failed_put_back_is_tried_again(db):
    ms = FakeMicrosoft(daily=60)
    grant(db, ms)
    ms.fail[("PATCH", "schedules")] = [500]
    assert restore_due_days(db, ms.client(), AFTER_MIDNIGHT) == 0
    assert restore_due_days(db, ms.client(), AFTER_MIDNIGHT) == 1
    assert ms.minutes(MONDAY) == 60


def test_last_weeks_raise_is_put_back_before_a_new_one(db):
    ms = FakeMicrosoft(daily=60)
    grant(db, ms, "r1")
    result = grant(db, ms, "r2", now=NOW + timedelta(days=7))
    assert (result.base_minutes, result.new_minutes) == (60, 75)


def test_no_limit_today_records_the_reward_and_writes_nothing(db):
    for ms, rid in ((FakeMicrosoft(enabled=False), "a"), (FakeMicrosoft(daily=1440), "b")):
        assert grant(db, ms, rid).method == "none"
        assert ms.writes() == []


def test_no_allowed_hours_left_asks_a_parent_who_can_open_a_window(db):
    ms = FakeMicrosoft(intervals=[{"begin": "14:00:00", "end": "16:30:00"}])  # it is 17:00
    with pytest.raises(NeedsParent) as exc:
        grant(db, ms)
    assert exc.value.code == "not_playable_today"
    assert ms.writes() == []
    assert grant(db, ms, allow_outside_hours=True).method == "window"
    assert running(ms).allowed_until == NOW + timedelta(minutes=15)
    assert ms.minutes(MONDAY) == 60


def test_hours_later_today_are_enough(db):
    ms = FakeMicrosoft(intervals=[{"begin": "18:00:00", "end": "20:00:00"}])
    assert grant(db, ms).method == "daily"


def test_a_parents_lock_is_never_lifted_without_them(db, monkeypatch):
    for method in ("daily", "window"):
        monkeypatch.setattr(grants_module.settings, "familysafety_grant_method", method)
        ms = FakeMicrosoft()
        lock(ms)
        with pytest.raises(NeedsParent) as exc:
            grant(db, ms)
        assert exc.value.code == "locked_by_parent"
        assert ms.writes() == []
        assert running(ms).locked
    grant(db, ms, allow_outside_hours=True)
    assert not running(ms).locked


def test_an_unknown_lock_state_stops_a_window_but_not_a_higher_limit(db, monkeypatch):
    ms = FakeMicrosoft()
    ms.fail[("GET", "overrides")] = [404]
    assert grant(db, ms, "r1").method == "daily"
    monkeypatch.setattr(grants_module.settings, "familysafety_grant_method", "window")
    ms.fail[("GET", "overrides")] = [404]
    with pytest.raises(FamilySafetyError):
        grant(db, ms, "r2")
    assert ms.overrides == []


def test_windows_follow_each_other(db, monkeypatch):
    monkeypatch.setattr(grants_module.settings, "familysafety_grant_method", "window")
    ms = FakeMicrosoft(platform="Desktop")
    grant(db, ms, "r1", 15)
    grant(db, ms, "r2", 30, now=NOW + timedelta(minutes=5))
    assert running(ms).allowed_until == NOW + timedelta(minutes=45)
    assert db.query(RaisedDay).count() == 0


def test_an_unconfigured_child(db):
    with pytest.raises(UnknownChildError):
        grant_reward(db, FakeMicrosoft().client(), reward_id="x", child_id="child9", minutes=5)
