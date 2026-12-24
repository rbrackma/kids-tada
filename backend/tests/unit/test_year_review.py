"""A child's year in review (ADR-0064, step 5)."""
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
from app.services.year_review import (
    card_enabled,
    default_day,
    kiosk_card,
    set_card_enabled,
    year_review,
)

DAY = date(2026, 12, 16)


@pytest.fixture(autouse=True)
def family(monkeypatch):
    _children(monkeypatch)
    monkeypatch.setattr(stats, "today_local", lambda: DAY)


def _children(monkeypatch, coin_pool=False):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Lina", "", "#000000", "t.json", coin_pool=coin_pool),
        ChildConfig("child2", "Hugo", "", "#000000", "t.json", coin_pool=coin_pool),
    ])
    monkeypatch.setattr(settings, "timezone", "Europe/Paris")


def _at(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 12)


def _coin(db, reason, amount, day, child="child1"):
    db.add(CoinTransaction(child_id=child, amount=amount, reason=reason, created_at=_at(day)))


def _tasks(db, day, done, total=2, list_id="l1", child="child1"):
    db.add(TaskDayCount(child_id=child, list_id=list_id, day=day, label="Matin", tasks_total=total,
                        tasks_done=done, updated_at=_at(day)))


def _bought(db, title, day, owner="child1", undone=None):
    db.add(RewardPurchase(reward_id=1, owner_id=owner, child_id="child1", title=title, coin_cost=30,
                          purchased_at=_at(day), undone_at=undone))


class TestWhichYear:
    def test_in_january_it_looks_back_on_the_year_that_ended(self):
        assert default_day("year", date(2027, 1, 3)) == date(2026, 12, 31)
        assert default_day("year", date(2027, 2, 1)) == date(2027, 2, 1)
        assert default_day("school_year", date(2027, 1, 3)) == date(2027, 1, 3)

    def test_a_running_year_and_a_finished_one(self, db):
        assert year_review(db, "child1")["running"] is True
        past = year_review(db, "child1", "year", date(2025, 5, 1))
        assert (past["period"]["start"], past["period"]["end"], past["running"]) == ("2025-01-01", "2025-12-31", False)

    def test_school_year(self, db):
        assert year_review(db, "child1", "school_year")["period"]["start"] == "2026-09-01"

    @pytest.mark.parametrize(("who", "kind", "error"), [
        ("nobody", "year", LookupError), ("family", "year", LookupError), ("child1", "month", ValueError),
    ])
    def test_only_a_known_child_and_a_year(self, db, who, kind, error):
        with pytest.raises(error):
            year_review(db, who, kind)


class TestCoins:
    def test_earned_and_best_month_without_what_was_lost(self, db):
        _coin(db, "task_completion", 5, date(2026, 3, 2))
        _coin(db, "bonus", 9, date(2026, 10, 5))
        _coin(db, "Tablette", -4, date(2026, 10, 6))  # a penalty
        _coin(db, "task_completion", 99, date(2025, 12, 31))  # last year
        _coin(db, "task_completion", 99, date(2026, 5, 1), child="child2")
        db.commit()
        review = year_review(db, "child1")
        assert review["coins"] == {"earned": 14, "best_month": {"start": "2026-10-01", "earned": 9}}
        assert "lost" not in str(review)

    def test_an_empty_year_has_no_best_month_and_no_run(self, db):
        review = year_review(db, "child1")
        assert review["coins"] == {"earned": 0, "best_month": None}
        assert review["tasks"] == {"done": 0, "longest_run": None}


class TestLongestRun:
    def test_an_unfinished_day_breaks_it_a_day_without_tasks_does_not(self, db):
        for day, done in [(1, 2), (2, 1), (3, 2), (4, 2), (7, 2), (8, 0), (9, 2)]:
            _tasks(db, date(2026, 12, day), done)
        db.commit()
        # 5 and 6 December have no list: Thursday, Friday and Monday follow each other.
        assert year_review(db, "child1")["tasks"]["longest_run"] == {"days": 3, "start": "2026-12-03", "end": "2026-12-07"}

    def test_every_list_of_the_day_must_be_finished(self, db):
        _tasks(db, date(2026, 12, 1), 2)
        _tasks(db, date(2026, 12, 1), 0, list_id="l2")
        _tasks(db, date(2026, 12, 2), 2, child="child2")
        db.commit()
        assert year_review(db, "child1")["tasks"]["longest_run"] is None

    def test_it_stays_inside_the_year(self, db):
        _tasks(db, date(2025, 12, 31), 2)
        _tasks(db, date(2026, 1, 1), 2)
        db.commit()
        assert year_review(db, "child1")["tasks"]["longest_run"]["days"] == 1


class TestRewards:
    def test_in_order_without_the_undone_ones(self, db):
        _bought(db, "Livre", date(2026, 6, 1))
        _bought(db, "Glace", date(2026, 2, 1))
        _bought(db, "Erreur", date(2026, 3, 1), undone=_at(date(2026, 3, 1)))
        _bought(db, "À Hugo", date(2026, 4, 1), owner="child2")
        _bought(db, "Parc", date(2026, 5, 1), owner="common")
        db.commit()
        assert [r["title"] for r in year_review(db, "child1")["rewards"]] == ["Glace", "Livre"]

    def test_the_family_pot_counts_for_a_child_who_shares_it(self, db, monkeypatch):
        _children(monkeypatch, coin_pool=True)
        _bought(db, "Parc", date(2026, 5, 1), owner="common")
        db.commit()
        assert year_review(db, "child2")["rewards"] == [
            {"date": "2026-05-01", "title": "Parc", "coins": 30, "shared": True}]


def test_the_rest_of_the_story(db):
    db.add(TaskOccurrence(id="t1", child_id="child1", google_task_id="t", occurrence_date=DAY, title="Lit",
                          completed_at=_at(DAY)))
    db.add(ScreenTimeReward(rule_id=1, child_id="child1", reward_date=DAY, provider="steam", task_list_id="l",
                            task_list_label="Matin", device="Steam", minutes=45, claimed_at=_at(DAY)))
    db.add(PlayTimeDay(child_id="child1", provider="steam", day=DAY, minutes=70, updated_at=_at(DAY)))
    db.add(CoinBonus(child_id="child1", amount=3, time_band="18:00", message="Bravo", created_at=_at(DAY)))
    for acknowledged, penalised in [(_at(DAY), None), (None, _at(DAY))]:
        db.add(Countdown(child_id="child1", label="Table", duration_seconds=60, penalty_coins=1, mode="stop",
                         source="kiosk", started_at=_at(DAY), acknowledged_at=acknowledged, penalty_applied_at=penalised))
    db.commit()
    review = year_review(db, "child1")
    assert review["tasks"]["done"] == 1
    assert review["screen_time"] == {"earned": 45, "steam_played": 70}
    assert review["bonuses"] == {"count": 1, "coins": 3, "messages": [{"date": "2026-12-16", "coins": 3, "message": "Bravo"}]}
    assert review["countdowns_in_time"] == 1


# ─── The kiosk's card ────────────────────────────────────────────────────────────────────────


def _today(monkeypatch, day):
    monkeypatch.setattr(stats, "today_local", lambda: day)


@pytest.mark.parametrize(("day", "shown"), [
    (date(2026, 12, 24), False), (date(2026, 12, 25), True), (date(2026, 12, 31), True),
    (date(2027, 1, 1), True), (date(2027, 1, 6), True), (date(2027, 1, 7), False), (date(2027, 6, 26), False),
])
def test_the_card_is_only_there_around_new_year(db, monkeypatch, day, shown):
    _coin(db, "task", 5, date(2026, 5, 4))
    set_card_enabled(db, True)
    _today(monkeypatch, day)
    card = kiosk_card(db, "child1")
    assert (card is not None) == shown
    if shown:
        assert card["year"] == 2026 and card["coins"]["earned"] == 5


def test_the_card_is_off_until_a_parent_switches_it_on(db, monkeypatch):
    _coin(db, "task", 5, date(2026, 5, 4))
    _today(monkeypatch, date(2026, 12, 26))
    assert not card_enabled(db) and kiosk_card(db, "child1") is None
    set_card_enabled(db, True)
    assert kiosk_card(db, "child1") is not None
    set_card_enabled(db, False)
    assert not card_enabled(db) and kiosk_card(db, "child1") is None


def test_the_card_has_only_what_the_adr_allows_and_nothing_of_a_sibling(db, monkeypatch):
    _coin(db, "task", 5, date(2026, 5, 4), child="child2")
    set_card_enabled(db, True)
    _today(monkeypatch, date(2026, 12, 26))
    assert kiosk_card(db, "child1") is None  # an empty year: no card rather than zeros
    assert set(kiosk_card(db, "child2")) == {"year", "coins", "rewards", "bonuses"}
