"""What is feasible (ADR-0064, step 4): the 8-week pace, holidays left out, days per reward."""
from datetime import date, datetime, timedelta

import pytest

from app.models import CoinTransaction, Reward
from app.services import feasible

TODAY = date(2026, 12, 21)  # a Monday


def _children(monkeypatch, coin_pool=False):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Lina", "", "#000000", "c.json", "t.json", coin_pool=coin_pool),
        ChildConfig("child2", "Hugo", "", "#000000", "c.json", "t.json", coin_pool=coin_pool),
    ])
    monkeypatch.setattr(settings, "timezone", "Europe/Paris")
    monkeypatch.setattr(feasible, "today_local", lambda: TODAY)


def _coins(db, child, amount, day, reason="task_completion"):
    db.add(CoinTransaction(child_id=child, amount=amount, reason=reason,
                           created_at=datetime(day.year, day.month, day.day, 11)))


def _weekdays(start: date, end: date) -> set[date]:
    return {start + timedelta(days=i) for i in range((end - start).days + 1)
            if (start + timedelta(days=i)).weekday() < 5}


class TestHolidays:
    def test_a_weekend_and_one_day_off_are_not_holidays(self):
        lessons = _weekdays(date(2026, 11, 2), date(2026, 11, 27)) - {date(2026, 11, 13)}  # a Friday off
        assert feasible.holidays_from_lessons(lessons, date(2026, 11, 2), date(2026, 11, 20)) == set()

    def test_more_than_three_days_without_a_lesson_is_holidays(self):
        # Autumn holidays: last lesson Friday 16 October, back Monday 2 November.
        lessons = _weekdays(date(2026, 10, 5), date(2026, 10, 16)) | _weekdays(date(2026, 11, 2), date(2026, 11, 13))
        out = feasible.holidays_from_lessons(lessons, date(2026, 10, 5), date(2026, 11, 13))
        assert min(out) == date(2026, 10, 17) and max(out) == date(2026, 11, 1) and len(out) == 16

    def test_no_lesson_until_the_horizon_is_holidays_but_before_the_first_we_cant_tell(self):
        # Christmas: last lesson Friday 18 December, nothing known after.
        lessons = _weekdays(date(2026, 12, 7), date(2026, 12, 18))
        out = feasible.holidays_from_lessons(lessons, date(2026, 12, 1), date(2026, 12, 20))
        assert out == {date(2026, 12, 19), date(2026, 12, 20)}  # 1-6 December: before the first lesson, kept


class TestPace:
    def test_net_coins_per_day_over_8_weeks_without_purchases(self, db, monkeypatch):
        _children(monkeypatch)
        monkeypatch.setattr(feasible, "school_holidays", lambda *_: None)  # no timetable
        for i in range(1, 57):
            _coins(db, "child1", 5, TODAY - timedelta(days=i))
        _coins(db, "child1", -14, TODAY - timedelta(days=3), reason="Tablette")  # a penalty: counts
        _coins(db, "child1", -100, TODAY - timedelta(days=2), reason="reward_redeemed")  # spending: doesn't
        _coins(db, "child1", 500, TODAY - timedelta(days=60))  # older than 8 weeks
        _coins(db, "child1", 50, TODAY)  # today isn't over: not counted
        db.commit()
        pace = feasible.child_pace(db, "child1", TODAY)
        assert (pace["start"], pace["end"], pace["days"]) == ("2026-10-26", "2026-12-20", 56)
        assert pace["coins"] == 56 * 5 - 14 and pace["per_day"] == 4.8
        assert pace["holidays_known"] is False

    def test_holidays_are_left_out_and_a_new_child_starts_at_their_first_coin(self, db, monkeypatch):
        _children(monkeypatch)
        holidays = {date(2026, 12, 19), date(2026, 12, 20)}
        monkeypatch.setattr(feasible, "school_holidays", lambda *_: holidays)
        for i in range(1, 11):
            _coins(db, "child2", 3, TODAY - timedelta(days=i))  # from 11 December
        _coins(db, "child2", 30, date(2026, 12, 20))  # a holiday: left out
        db.commit()
        pace = feasible.child_pace(db, "child2", TODAY)
        assert pace["start"] == "2026-12-11" and pace["days"] == 8 and pace["holiday_days"] == 2
        assert pace["coins"] == 8 * 3 and pace["per_day"] == 3.0

    def test_a_child_without_coins_has_no_pace(self, db, monkeypatch):
        _children(monkeypatch)
        monkeypatch.setattr(feasible, "school_holidays", lambda *_: None)
        assert feasible.child_pace(db, "child1", TODAY)["per_day"] is None


class TestRewards:
    def test_days_for_the_full_price_and_from_today_balance(self, db, monkeypatch):
        _children(monkeypatch)
        monkeypatch.setattr(feasible, "school_holidays", lambda *_: None)
        for i in range(1, 57):
            _coins(db, "child1", 4, TODAY - timedelta(days=i))  # 4 a day, 224 in the bank
        db.add_all([
            Reward(child_id="child1", title="Cinéma", coin_cost=300, position=1),
            Reward(child_id="child1", title="Glace", coin_cost=20, position=2),
            Reward(child_id="child1", title="Déjà pris", coin_cost=50, position=3, redeemed_at=datetime(2026, 12, 1)),
            Reward(child_id="child2", title="Pas à Lina", coin_cost=10, position=1),
        ])
        db.commit()
        data = feasible.feasible(db, "child1")
        [account] = data["accounts"]
        assert account["per_day"] == 4.0 and account["balance"] == 224
        assert [(r["title"], r["days_full"], r["days_left"]) for r in account["rewards"]] == [
            ("Glace", 5, 0), ("Cinéma", 75, 19),
        ]

    def test_the_family_pot_adds_the_pooled_children_paces(self, db, monkeypatch):
        _children(monkeypatch, coin_pool=True)
        monkeypatch.setattr(feasible, "school_holidays", lambda *_: None)
        for i in range(1, 57):
            _coins(db, "child1", 2, TODAY - timedelta(days=i))
            _coins(db, "child2", 3, TODAY - timedelta(days=i))
        db.add(Reward(child_id="common", title="Parc d'attractions", coin_cost=1000, position=1))
        db.commit()
        data = feasible.feasible(db, "family")
        [pool] = data["accounts"]
        assert pool["id"] == "pool" and pool["per_day"] == 5.0 and pool["balance"] == 280
        assert pool["rewards"][0]["days_full"] == 200 and pool["rewards"][0]["days_left"] == 144

    def test_unknown_child(self, db, monkeypatch):
        _children(monkeypatch)
        with pytest.raises(LookupError):
            feasible.feasible(db, "nobody")


def test_the_school_module_down_means_holidays_unknown(monkeypatch):
    from app.core.config import settings
    from app.services import timetable

    monkeypatch.setattr(settings, "homework_provider_url", "http://school:8005")

    def down(*_a, **_k):
        raise timetable.ProviderUnavailableError("down")
    monkeypatch.setattr(timetable, "_get", down)
    assert feasible.school_holidays("child1", date(2026, 11, 1), date(2026, 12, 20)) is None
