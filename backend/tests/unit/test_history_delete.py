"""Deleting history in Admin (ADR-0067): gone from the lists, while coins, Stats and "already
done" don't move."""
from datetime import date, timedelta

import pytest

from app.models import CoinBonus, CoinTransaction, Countdown, HomeworkCompletion, ScreenTimeReward
from app.services import stats
from app.services.bonuses import (
    BonusUnavailableError,
    claim_bonus,
    delete_bonus_from_history,
    delete_bonus_history,
    list_bonuses,
)
from app.services.coins import get_balance, start_of_today_utc_naive
from app.services.countdowns import (
    MAX_TYPED_LENGTH,
    CountdownNotFoundError,
    delete_countdown_from_history,
    delete_countdown_history,
    enforce_penalty,
    extra_tasks_of,
    list_active_countdowns_for_child,
    list_countdowns,
    start_countdown,
)
from app.services.history import HistoryEntryInUseError
from app.services.homework import (
    count_completion_history,
    delete_completion_from_history,
    delete_completion_history,
    list_completions,
)
from app.services.screen_time import (
    delete_reward_from_history,
    delete_reward_history,
    list_recent_rewards,
    list_reward_history,
)
from app.services.tasks import _today_local


@pytest.fixture(autouse=True)
def children(monkeypatch):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Lina", "", "#000000", "t.json"),
    ])


def add_past(db):
    old = start_of_today_utc_naive() - timedelta(days=3)
    today = start_of_today_utc_naive() + timedelta(minutes=1)
    day = _today_local()
    db.add_all([
        *[Countdown(child_id="child1", label=f"old {i}", duration_seconds=60, penalty_coins=1, started_at=old,
                    acknowledged_at=old, mode="listen", extra_tasks='[{"label": "long text", "done": true}]')
          for i in range(3)],
        Countdown(child_id="child1", label="finished today", duration_seconds=60, penalty_coins=1,
                  started_at=today, acknowledged_at=today),
        Countdown(child_id="child1", label="running", duration_seconds=60, penalty_coins=1, started_at=today),
        *[CoinBonus(child_id="child1", amount=2, time_band="08:00", created_at=old, claimed_at=old, message="bravo")
          for _ in range(3)],
        CoinBonus(child_id="child1", amount=2, time_band="08:00", created_at=today),
        CoinTransaction(child_id="child1", amount=6, reason="bonus", created_at=old),
        *[HomeworkCompletion(id=f"hw{i}", child_id="child1", subject="MATHS", due_date=date(2026, 12, 1),
                             coins_awarded=1, completed_at=old) for i in range(2)],
        HomeworkCompletion(id="hw-today", child_id="child1", subject="MATHS", due_date=date(2026, 12, 1),
                           coins_awarded=1, completed_at=today),
        ScreenTimeReward(rule_id=1, child_id="child1", reward_date=day - timedelta(days=2), task_list_id="l",
                         device="PC", minutes=15, claimed_at=old, granted_at=old),
        ScreenTimeReward(rule_id=2, child_id="child1", reward_date=day - timedelta(days=2), task_list_id="l",
                         device="PC", minutes=15, claimed_at=old),
        ScreenTimeReward(rule_id=3, child_id="child1", reward_date=day, task_list_id="l", device="PC", minutes=15),
    ])
    db.commit()


@pytest.fixture
def past(db):
    add_past(db)


def test_emptying_every_history_leaves_coins_and_stats_alone(db, past):
    figures = lambda: (stats.stats(db, "child1", "year"), get_balance(db, "child1"))
    before = figures()

    assert delete_countdown_history(db) == 3
    assert delete_bonus_history(db) == 3
    assert delete_completion_history(db) == 2
    assert delete_reward_history(db) == 1

    assert figures() == before
    assert {c.label for c in list_countdowns(db)} == {"finished today", "running"}
    assert len(list_bonuses(db)) == 1
    assert [c.id for c in list_completions(db)] == ["hw-today"]
    assert list_reward_history(db) == []
    assert db.get(HomeworkCompletion, "hw0") is not None  # still done, still paid once


def test_a_deleted_superhero_leaves_no_text_in_the_database(db, past):
    delete_countdown_history(db)
    rows = db.query(Countdown).filter(Countdown.started_at < start_of_today_utc_naive()).all()
    assert [(c.label, c.extra_tasks, c.listen_tasks) for c in rows] == [("", None, None)] * 3


def test_one_entry_at_a_time(db, past):
    first = list_countdowns(db, "history")[0]
    delete_countdown_from_history(db, first.id)
    delete_bonus_from_history(db, list_bonuses(db, "history")[0].id)
    delete_completion_from_history(db, "hw1")
    delete_reward_from_history(db, list_reward_history(db)[0].id)

    assert len(list_countdowns(db, "history")) == 2
    assert len(list_bonuses(db, "history")) == 2
    assert [c.id for c in list_completions(db, scope="history")] == ["hw0"]
    assert list_reward_history(db) == []


def test_one_child_s_homework_history(db, past):
    db.get(HomeworkCompletion, "hw1").child_id = "child2"
    db.commit()
    assert [c.id for c in list_completions(db, scope="history", child_id="child2")] == ["hw1"]
    assert (count_completion_history(db), count_completion_history(db, "child2")) == (2, 1)

    assert delete_completion_history(db, "child2") == 1
    assert [c.id for c in list_completions(db, scope="history")] == ["hw0"]


def test_deleting_one_of_today_stops_it_first_and_costs_nothing(db, past):
    before = get_balance(db, "child1")
    running = next(c for c in list_countdowns(db) if c.label == "running")
    assert [c.id for c in list_active_countdowns_for_child(db, "child1")] == [running.id]
    for countdown in list_countdowns(db, "current"):
        delete_countdown_from_history(db, countdown.id)
    waiting = list_bonuses(db, "current")[0]
    delete_bonus_from_history(db, waiting.id)

    assert list_countdowns(db, "current") == [] and list_bonuses(db, "current") == []
    assert list_active_countdowns_for_child(db, "child1") == []
    assert running.cancelled_at is not None and running.penalty_applied_at is None
    with pytest.raises(BonusUnavailableError):
        claim_bonus(db, "child1", waiting.id)
    assert get_balance(db, "child1") == before


def test_a_superhero_just_finished_leaves_the_kiosk_when_deleted(db):
    countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
    enforce_penalty(db, countdown.id)
    assert len(list_active_countdowns_for_child(db, "child1")) == 1
    balance = get_balance(db, "child1")
    delete_countdown_from_history(db, countdown.id)
    assert list_active_countdowns_for_child(db, "child1") == []
    assert get_balance(db, "child1") == balance


def test_a_reward_of_today_goes_once_it_is_settled(db, past):
    today = next(r for r in list_recent_rewards(db) if r.reward_date == _today_local())
    with pytest.raises(HistoryEntryInUseError):
        delete_reward_from_history(db, today.id)  # the child can still claim it
    today.claimed_at = today.granted_at = start_of_today_utc_naive()
    db.commit()
    delete_reward_from_history(db, today.id)
    assert today not in list_recent_rewards(db)


def test_a_reward_waiting_for_a_parent_is_not_history(db, past):
    waiting = next(r for r in list_recent_rewards(db) if r.claimed_at and not r.granted_at)
    with pytest.raises(HistoryEntryInUseError):
        delete_reward_from_history(db, waiting.id)
    delete_reward_history(db)
    assert waiting in list_recent_rewards(db)


def test_deleting_twice_is_harmless_and_an_unknown_one_is_refused(db, past):
    first = list_countdowns(db, "history")[0].id
    delete_countdown_from_history(db, first)
    delete_countdown_from_history(db, first)
    with pytest.raises(CountdownNotFoundError):
        delete_countdown_from_history(db, 9999)


def test_a_typed_task_is_a_hundred_characters_at_most_icons_included(db):
    countdown = start_countdown(db, child_id="child1", pool=False, label="", duration_seconds=60, penalty_coins=1,
                                mode="listen", extra_tasks=["🧹" * 150, "short"])
    long, short = (t["label"] for t in extra_tasks_of(countdown))
    assert long == "🧹" * MAX_TYPED_LENGTH and short == "short"


@pytest.fixture
def api_db():
    """In-memory, shared with the TestClient's own thread."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.session import Base, get_db
    from app.main import app

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as session:
        app.dependency_overrides[get_db] = lambda: session
        yield session
        app.dependency_overrides.pop(get_db, None)


def test_the_endpoints(client, api_db):
    add_past(api_db)
    running = next(c.id for c in list_countdowns(api_db) if c.label == "running")
    old = list_countdowns(api_db, "history")[0].id

    assert client.delete(f"/countdowns/{running}").status_code == 204
    assert client.delete(f"/countdowns/{old}").status_code == 204
    assert client.delete("/countdowns/9999").status_code == 404
    assert client.delete("/countdowns/history").json() == {"deleted": 2}
    assert client.delete("/bonuses/history").json() == {"deleted": 3}
    assert client.delete("/homework/completions/hw0").status_code == 204
    assert client.delete("/homework/completions/history").json() == {"deleted": 1}
    assert len(client.get("/screen-time/rewards?scope=history&limit=10").json()) == 1
    assert client.delete("/screen-time/rewards/history").json() == {"deleted": 1}
    assert client.get("/screen-time/rewards?scope=history&limit=10").json() == []


def test_the_real_number_comes_with_every_history(client, api_db):
    """Not only « 10+ »: how many there are, whatever the page asked for."""
    add_past(api_db)
    for path, expected in [
        ("/countdowns?scope=history", 3), ("/bonuses?scope=history", 3),
        ("/homework/completions?scope=history", 2), ("/screen-time/rewards?scope=history", 1),
        ("/rewards/history?owner_id=child1", 0),
    ]:
        page = client.get(f"{path}&limit=1", headers={"Origin": "http://nas.test:9999"})
        assert page.headers["X-Total-Count"] == str(expected), path
        assert "X-Total-Count" in page.headers["access-control-expose-headers"]
    client.delete("/bonuses/history")
    assert client.get("/bonuses?scope=history&limit=1").headers["X-Total-Count"] == "0"
