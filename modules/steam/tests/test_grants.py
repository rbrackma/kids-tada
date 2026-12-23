"""Granting: base + minutes for today, verified by reading it back; weekly restore."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import SteamChildConfig
from app.models import Grant
from app.services import grants as grants_module
from app.services.grants import (
    NotPlayableToday,
    UnknownChildError,
    grant_reward,
    restore_due_grants,
)
from app.services.steam_client import ALL_DAY_MASK, SteamError
from tests.conftest import CHILD, use_children
from tests.fakes import OTHER_SETTING, FakeSteam

NOW = datetime(2026, 12, 14, 16, 0, tzinfo=UTC)  # a Monday, 17:00 in Paris
AFTER_MIDNIGHT = datetime(2026, 12, 14, 23, 30, tzinfo=UTC)  # Tuesday 00:30 in Paris
MONDAY = 1


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    use_children(monkeypatch, SteamChildConfig(id="child1", steamid=CHILD))
    monkeypatch.setattr(grants_module.settings, "steam_timezone", "Europe/Paris")
    monkeypatch.setattr(grants_module.settings, "steam_grant_method", "temporary")


def method(monkeypatch, name):
    monkeypatch.setattr(grants_module.settings, "steam_grant_method", name)


def grant(db, steam, rid="r1", minutes=20, now=NOW, pin=None):
    return grant_reward(db, steam, reward_id=rid, child_id="child1", minutes=minutes, now=now, pin=pin)


def test_temporary_override_adds_minutes_until_midnight(db):
    steam = FakeSteam(daily=60)
    result = grant(db, steam, pin="1234")
    p = steam.get_playtime(CHILD)
    assert p.temporary.minutes == 80
    assert p.temporary_expires == int(datetime(2026, 12, 14, 23, 0, tzinfo=UTC).timestamp())  # Paris midnight
    assert [d.minutes for d in p.days] == [60] * 7  # the weekly schedule is untouched
    assert OTHER_SETTING in steam.fields
    assert steam.writes == [("set_settings", CHILD, "1234")]
    assert (result.base_minutes, result.new_minutes) == (60, 80)


def test_two_rewards_the_same_day_add_up(db):
    steam = FakeSteam(daily=60)
    grant(db, steam, "r1", 20)
    second = grant(db, steam, "r2", 15, now=NOW + timedelta(hours=1))
    assert (second.base_minutes, second.new_minutes) == (80, 95)


def test_a_retry_never_grants_twice(db):
    steam = FakeSteam()
    grant(db, steam)
    grant(db, steam)
    assert len(steam.writes) == 1


def test_no_limit_today_is_recorded_without_writing(db):
    steam = FakeSteam(limited=False)
    result = grant(db, steam)
    assert steam.writes == [] and result.base_minutes is None


def test_a_write_steam_ignores_fails_and_records_nothing(db):
    with pytest.raises(SteamError, match="reads 60"):
        grant(db, FakeSteam(ignore_writes=True))
    assert db.get(Grant, "r1") is None


def test_reaching_a_whole_day_means_unlimited(db):
    assert grant(db, FakeSteam(daily=1430), minutes=60).new_minutes == 1440


def test_unknown_child(db):
    with pytest.raises(UnknownChildError):
        grant_reward(db, FakeSteam(), reward_id="r1", child_id="nobody", minutes=20, now=NOW)


# ─── weekly method ───────────────────────────────────────────────────────────


def test_weekly_raises_today_only_and_is_restored_after_midnight(db, monkeypatch):
    method(monkeypatch, "weekly")
    steam = FakeSteam(daily=60)
    grant(db, steam)
    assert [d.minutes for d in steam.get_playtime(CHILD).days] == [60, 80, 60, 60, 60, 60, 60]

    assert restore_due_grants(db, steam, now=NOW + timedelta(hours=1)) == 0  # not midnight yet
    assert restore_due_grants(db, steam, now=AFTER_MIDNIGHT) == 1
    assert steam.get_playtime(CHILD).days[MONDAY].minutes == 60
    assert OTHER_SETTING in steam.fields
    assert restore_due_grants(db, steam, now=AFTER_MIDNIGHT) == 0  # done once


def test_two_weekly_rewards_restore_to_the_first_original(db, monkeypatch):
    method(monkeypatch, "weekly")
    steam = FakeSteam(daily=60)
    grant(db, steam, "r1", 20)
    grant(db, steam, "r2", 10, now=NOW + timedelta(hours=1))
    assert steam.get_playtime(CHILD).days[MONDAY].minutes == 90
    assert restore_due_grants(db, steam, now=AFTER_MIDNIGHT) == 2
    assert steam.get_playtime(CHILD).days[MONDAY].minutes == 60


def test_a_cap_a_parent_changed_since_is_left_alone(db, monkeypatch):
    method(monkeypatch, "weekly")
    steam = FakeSteam(daily=60)
    grant(db, steam)
    from app.services.steam_client import with_weekly_day

    steam.fields = with_weekly_day(steam.get_playtime(CHILD), MONDAY, 45)  # parent's own change
    restore_due_grants(db, steam, now=AFTER_MIDNIGHT)
    assert steam.get_playtime(CHILD).days[MONDAY].minutes == 45


# ─── days with no allowed hours (Steam's "None") ─────────────────────────────

NO_HOURS_MONDAY = [ALL_DAY_MASK, 0, ALL_DAY_MASK, ALL_DAY_MASK, ALL_DAY_MASK, ALL_DAY_MASK, ALL_DAY_MASK]


def test_a_day_with_no_allowed_hours_is_refused_for_a_parent_to_decide(db):
    steam = FakeSteam(daily=120, windows=NO_HOURS_MONDAY)
    with pytest.raises(NotPlayableToday):
        grant(db, steam)
    assert steam.writes == [] and db.get(Grant, "r1") is None


def test_a_parent_override_opens_today_only(db, monkeypatch):
    method(monkeypatch, "weekly")  # whatever the method: the override is always one-day
    steam = FakeSteam(daily=120, windows=NO_HOURS_MONDAY)
    result = grant_reward(db, steam, reward_id="r1", child_id="child1", minutes=30, now=NOW, allow_outside_hours=True)
    p = steam.get_playtime(CHILD)
    assert (p.temporary.minutes, p.temporary.windows) == (150, ALL_DAY_MASK)
    assert p.days[MONDAY].windows == 0 and p.days[MONDAY].minutes == 120  # weekly untouched
    assert (result.method, result.new_minutes) == ("temporary", 150)


# 14:00-20:00 on Monday; NOW is 17:00 in Paris.
AFTERNOON = [ALL_DAY_MASK, sum(1 << s for s in range(28, 40)), *[ALL_DAY_MASK] * 5]


def outside(db, steam, now, rid="r1"):
    return grant_reward(db, steam, reward_id=rid, child_id="child1", minutes=30, now=now, allow_outside_hours=True)


def test_after_todays_hours_a_parent_opens_the_rest_of_the_day(db):
    steam = FakeSteam(daily=0, windows=AFTERNOON)
    outside(db, steam, NOW + timedelta(hours=3))  # 20:00, just over
    p = steam.get_playtime(CHILD)
    assert (p.temporary.minutes, p.temporary.windows) == (30, ALL_DAY_MASK)
    assert p.days[MONDAY].windows == AFTERNOON[MONDAY]


def test_while_hours_are_left_today_they_stay_as_they_are(db):
    steam = FakeSteam(daily=60, windows=AFTERNOON)
    outside(db, steam, NOW + timedelta(hours=2, minutes=45))  # 19:45
    p = steam.get_playtime(CHILD)
    assert (p.temporary.minutes, p.temporary.windows) == (90, AFTERNOON[MONDAY])


def test_a_day_without_a_limit_keeps_none_when_its_hours_reopen(db):
    steam = FakeSteam(daily=1440, windows=AFTERNOON)
    outside(db, steam, NOW + timedelta(hours=4))
    p = steam.get_playtime(CHILD)
    assert (p.temporary.minutes, p.temporary.windows) == (1440, ALL_DAY_MASK)


def test_on_a_zero_day_a_reward_is_exactly_the_minutes_earned(db):
    steam = FakeSteam(daily=0)
    result = grant(db, steam, minutes=30)
    assert (result.base_minutes, result.new_minutes) == (0, 30)
    assert steam.get_playtime(CHILD).temporary.minutes == 30
