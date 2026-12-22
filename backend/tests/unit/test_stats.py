"""Admin's 📊 Stats (ADR-0064, step 2): periods, coins by source, and the house rules
(undos count as undone, lost apart from earned, "not recorded yet")."""
from datetime import date, datetime

import pytest

from app.models import (
    CoinBonus,
    CoinTransaction,
    Countdown,
    PlayTimeDay,
    RewardPurchase,
    ScreenTimeReward,
    TaskDayCount,
    TaskOccurrence,
)
from app.services import stats

DAY = date(2026, 12, 16)  # a Wednesday


def _children(monkeypatch, coin_pool=False):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Lina", "", "#000000", "c.json", "t.json", coin_pool=coin_pool),
        ChildConfig("child2", "Hugo", "", "#000000", "c.json", "t.json", coin_pool=coin_pool),
    ])
    monkeypatch.setattr(settings, "timezone", "Europe/Paris")


def _at(day: date, hour: int = 12) -> datetime:
    return datetime(day.year, day.month, day.day, hour)  # naive UTC, as stored


def _coin(db, child, reason, amount, day=DAY):
    db.add(CoinTransaction(child_id=child, amount=amount, reason=reason, created_at=_at(day)))


class TestPeriods:
    @pytest.mark.parametrize(("kind", "start", "end"), [
        ("week", date(2026, 12, 14), date(2026, 12, 20)),
        ("month", date(2026, 12, 1), date(2026, 12, 31)),
        ("year", date(2026, 1, 1), date(2026, 12, 31)),
        ("school_year", date(2026, 9, 1), date(2027, 8, 31)),
    ])
    def test_the_period_around_a_day(self, kind, start, end):
        p = stats.period_containing(kind, DAY)
        assert (p.start, p.end) == (start, end)

    def test_the_previous_period(self):
        assert stats.previous_period(stats.period_containing("month", DAY)).start == date(2026, 11, 1)
        assert stats.previous_period(stats.period_containing("school_year", date(2026, 3, 1))).start == date(2024, 9, 1)

    def test_a_month_is_drawn_week_by_week(self):
        buckets = stats._buckets(stats.period_containing("month", DAY))
        assert buckets[0] == (date(2026, 12, 1), date(2026, 12, 6))
        assert buckets[-1] == (date(2026, 12, 28), date(2026, 12, 31))


class TestCoins:
    def test_earned_by_source_undos_and_lost_apart(self, db, monkeypatch):
        _children(monkeypatch)
        _coin(db, "child1", "task_completion", 1)
        _coin(db, "child1", "task_completion", 1)
        _coin(db, "child1", "task_undo", -1)
        _coin(db, "child1", "homework_ahead", 3)
        _coin(db, "child1", "bonus", 5)
        _coin(db, "child1", "admin_adjustment", 2)
        _coin(db, "child1", "Tablette (triche ×2)", -4)  # a countdown penalty
        _coin(db, "child1", "reward_redeemed", -10)
        _coin(db, "child2", "task_completion", 7)  # someone else's
        _coin(db, "child1", "task_completion", 9, day=date(2026, 11, 20))  # last month
        db.commit()

        data = stats.stats(db, "child1", "month", DAY)
        coins = data["current"]["coins"]
        assert coins["by_source"] == {"tasks": 1, "homework": 0, "ahead": 3, "grades": 0, "scans": 0,
                                      "bonus": 5, "adjustments": 2}
        assert (coins["earned"], coins["lost"], coins["spent"]) == (11, 4, 10)
        assert data["previous"]["coins"]["earned"] == 9
        week = next(b for b in coins["rate"] if b["start"] == "2026-12-14")
        assert week["earned"] == 11

    def test_a_running_period_counts_only_the_days_so_far(self, db, monkeypatch):
        _children(monkeypatch)
        monkeypatch.setattr(stats, "today_local", lambda: date(2026, 12, 10))
        _coin(db, "child1", "task_completion", 20, day=date(2026, 12, 3))
        db.commit()
        coins = stats.stats(db, "child1", "month", DAY)["current"]["coins"]
        assert coins["per_day"] == 2.0  # 20 coins over 10 days, not 31
        assert next(b for b in coins["rate"] if b["start"] == "2026-12-07")["per_day"] == 0.0

    def test_a_running_period_is_compared_with_the_same_days_before(self, db, monkeypatch):
        _children(monkeypatch)
        monkeypatch.setattr(stats, "today_local", lambda: date(2026, 12, 10))
        _coin(db, "child1", "task_completion", 4, day=date(2026, 11, 5))
        _coin(db, "child1", "task_completion", 50, day=date(2026, 11, 25))  # after 10 November: left out
        db.commit()
        data = stats.stats(db, "child1", "month", date(2026, 12, 10))
        assert data["partial"] is True
        assert (data["previous"]["period"]["start"], data["previous"]["period"]["end"]) == ("2026-11-01", "2026-11-10")
        assert data["previous"]["coins"]["earned"] == 4
        assert stats.stats(db, "child1", "month", date(2026, 11, 10))["partial"] is False

    def test_the_family_adds_every_child(self, db, monkeypatch):
        _children(monkeypatch)
        _coin(db, "child1", "task_completion", 2)
        _coin(db, "child2", "task_completion", 3)
        db.commit()
        assert stats.stats(db, "family", "week", DAY)["current"]["coins"]["earned"] == 5

    def test_an_unknown_child_or_period_is_refused(self, db, monkeypatch):
        _children(monkeypatch)
        with pytest.raises(LookupError):
            stats.stats(db, "nobody", "week", DAY)
        with pytest.raises(ValueError):
            stats.stats(db, "child1", "decade", DAY)


class TestTheRest:
    def test_purchases_bonuses_screen_time_tasks_countdowns(self, db, monkeypatch):
        _children(monkeypatch)
        db.add_all([
            RewardPurchase(reward_id=1, owner_id="child1", child_id="child1", title="Cinéma", coin_cost=30,
                           purchased_at=_at(DAY)),
            RewardPurchase(reward_id=2, owner_id="child1", child_id="child1", title="Glace", coin_cost=5,
                           purchased_at=_at(DAY), undone_at=_at(DAY, 13)),
            CoinBonus(child_id="child1", amount=3, time_band="18", message="Bravo pour le rangement",
                      created_at=_at(DAY)),
            CoinBonus(child_id="child1", amount=9, time_band="18", created_at=_at(DAY), revoked_at=_at(DAY, 14)),
            ScreenTimeReward(rule_id=1, child_id="child1", reward_date=DAY, provider="steam", task_list_id="l1",
                             task_list_label="Avant de jouer", device="Lina", minutes=15, claimed_at=_at(DAY),
                             granted_at=_at(DAY, 13)),
            ScreenTimeReward(rule_id=1, child_id="child1", reward_date=date(2026, 12, 15), provider="steam",
                             task_list_id="l1", task_list_label="Avant de jouer", device="Lina", minutes=15,
                             revoked_at=_at(date(2026, 12, 15))),
            PlayTimeDay(child_id="child1", provider="steam", day=DAY, minutes=40, updated_at=_at(DAY)),
            TaskOccurrence(id="t1_2026-12-16", child_id="child1", google_task_id="t1", occurrence_date=DAY,
                           title="Ranger", completed_at=_at(DAY)),
            TaskOccurrence(id="t2_2026-12-16", child_id="child1", google_task_id="t2", occurrence_date=DAY,
                           title="Mettre la table", completed_at=_at(DAY), undone_at=_at(DAY, 13)),
            TaskDayCount(child_id="child1", list_id="l1", day=DAY, label="Avant de jouer", tasks_total=3,
                         tasks_done=3, updated_at=_at(DAY)),
            TaskDayCount(child_id="child1", list_id="l1", day=date(2026, 12, 15), label="Avant de jouer",
                         tasks_total=3, tasks_done=1, updated_at=_at(DAY)),
            Countdown(child_id="child1", label="Tablette", duration_seconds=300, penalty_coins=2,
                      started_at=_at(DAY), acknowledged_at=_at(DAY, 13)),
            Countdown(child_id="child1", label="Tablette", duration_seconds=300, penalty_coins=2,
                      started_at=_at(DAY), penalty_applied_at=_at(DAY, 13)),
        ])
        db.commit()

        cur = stats.stats(db, "child1", "week", DAY)["current"]
        assert cur["purchases"] == [{"date": "2026-12-16", "title": "Cinéma", "coins": 30, "owner": "child1"}]
        assert cur["bonuses"]["count"] == 1 and cur["bonuses"]["coins"] == 3
        assert cur["bonuses"]["messages"][0]["message"] == "Bravo pour le rangement"
        assert cur["screen_time"]["earned"] == 15 and cur["screen_time"]["played"] == {"steam": 40}
        assert cur["screen_time"]["by_status"] == {"granted": 15, "revoked": 15}
        assert cur["tasks"]["done"] == 1
        assert cur["tasks"]["lists"] == [{"child": "child1", "label": "Avant de jouer", "days": 2, "total": 6,
                                          "done": 4, "full_days": 1}]
        assert cur["countdowns"] == {"started": 2, "in_time": 1, "penalised": 1, "cancelled": 0}

    def test_steam_time_played_next_to_time_earned_day_by_day(self, db, monkeypatch):
        # ADR-0064 step 3: the same days side by side, Steam only (Family Link's usage can't
        # be read yet), a reward withdrawn the same day left out of earned.
        _children(monkeypatch)
        def reward(day, minutes, provider="steam", revoked=False, rule=1):
            return ScreenTimeReward(rule_id=rule, child_id="child1", reward_date=day, provider=provider,
                                    task_list_id="l1", task_list_label="Avant de jouer", device="Lina",
                                    minutes=minutes,
                                    # Withdrawn means never claimed: the list was unticked first.
                                    claimed_at=None if revoked else _at(day),
                                    granted_at=None if revoked else _at(day),
                                    revoked_at=_at(day, 13) if revoked else None)
        db.add_all([
            reward(date(2026, 12, 14), 15),
            reward(date(2026, 12, 14), 30, provider="family_link", rule=2),  # not Steam: not in the comparison
            reward(date(2026, 12, 16), 15),
            reward(date(2026, 12, 16), 15, revoked=True, rule=3),
            PlayTimeDay(child_id="child1", provider="steam", day=date(2026, 12, 14), minutes=50, updated_at=_at(DAY)),
            PlayTimeDay(child_id="child1", provider="steam", day=date(2026, 12, 16), minutes=20, updated_at=_at(DAY)),
            PlayTimeDay(child_id="child2", provider="steam", day=date(2026, 12, 16), minutes=90, updated_at=_at(DAY)),
        ])
        db.commit()

        steam = stats.stats(db, "child1", "week", DAY)["current"]["screen_time"]["steam"]
        assert len(steam) == 7
        assert steam[0] == {"start": "2026-12-14", "end": "2026-12-14", "earned": 15, "played": 50}
        assert steam[2] == {"start": "2026-12-16", "end": "2026-12-16", "earned": 15, "played": 20}
        assert steam[1]["earned"] == steam[1]["played"] == 0

        family = stats.stats(db, "family", "month", DAY)["current"]["screen_time"]
        assert sum(b["played"] for b in family["steam"]) == 160 == family["played_total"]
        assert sum(b["earned"] for b in family["steam"]) == 30
        assert [b["start"] for b in family["steam"]][:2] == ["2026-12-01", "2026-12-07"]

    def test_one_reward_in_two_places_counts_once_in_the_total(self, db, monkeypatch):
        # ADR-0066: 15 min of Windows and 20 of Steam at the same time is 20 minutes of play.
        _children(monkeypatch)
        db.add_all([
            ScreenTimeReward(rule_id=rule, child_id="child1", reward_date=day, provider=provider, bundle_id=bundle,
                             task_list_id="l1", task_list_label="Avant de jouer", device="PC", minutes=minutes,
                             claimed_at=_at(day), granted_at=_at(day))
            for rule, day, provider, bundle, minutes in (
                (1, DAY, "family_safety", "b1", 15), (2, DAY, "steam", "b1", 20),
                (1, date(2026, 12, 15), "family_safety", "b1", 15), (2, date(2026, 12, 15), "steam", "b1", 20),
                (3, DAY, "steam", None, 30),
            )
        ])
        db.commit()

        found = stats.stats(db, "child1", "week", DAY)["current"]["screen_time"]
        assert found["earned"] == 20 + 20 + 30
        assert found["by_provider"] == {"family_safety": 30, "steam": 70}
        assert found["by_status"] == {"granted": 70}

    def test_recorded_since_says_when_each_new_record_starts(self, db, monkeypatch):
        _children(monkeypatch)
        assert stats.recorded_since(db) == {"purchases": None, "task_counts": None, "play_time": None}
        db.add(TaskDayCount(child_id="child1", list_id="l1", day=DAY, label="x", tasks_total=1, tasks_done=0,
                            updated_at=_at(DAY)))
        db.commit()
        assert stats.recorded_since(db)["task_counts"] == "2026-12-16"

    def test_csv_has_both_periods_and_the_purchases(self, db, monkeypatch):
        _children(monkeypatch)
        db.add(RewardPurchase(reward_id=1, owner_id="child1", child_id="child1", title="=HYPERLINK()",
                              coin_cost=30, purchased_at=_at(DAY)))
        db.commit()
        rows = stats.csv_rows(stats.stats(db, "child1", "week", DAY))
        assert rows[0] == ["metric", "2026-12-14..2026-12-20", "2026-12-07..2026-12-13"]
        assert ["coins_earned", 0, 0] in rows
        assert rows[-1][0] == "reward 2026-12-16: =HYPERLINK()"  # made safe by the API's CSV writer
