"""History lists page instead of loading a whole table (ADR-0053): countdowns and bonuses."""
from datetime import datetime, timedelta

import pytest

from app.models import CoinBonus, Countdown
from app.services.bonuses import list_bonuses
from app.services.coins import start_of_today_utc_naive
from app.services.countdowns import list_countdowns


@pytest.fixture
def countdowns(db):
    today = start_of_today_utc_naive()
    old = today - timedelta(days=3)
    rows = []
    for i in range(25):  # 25 finished ones from three days ago
        rows.append(Countdown(child_id="child1", label=f"old {i}", duration_seconds=60, penalty_coins=1,
                              started_at=old + timedelta(minutes=i), acknowledged_at=old + timedelta(minutes=i, seconds=30)))
    rows.append(Countdown(child_id="child1", label="finished today", duration_seconds=60, penalty_coins=1,
                          started_at=today + timedelta(hours=1), acknowledged_at=today + timedelta(hours=1, minutes=1)))
    rows.append(Countdown(child_id="child1", label="running from yesterday", duration_seconds=60, penalty_coins=1,
                          started_at=today - timedelta(minutes=5)))
    db.add_all(rows)
    db.commit()
    return rows


def test_current_is_running_or_from_today(db, countdowns):
    labels = {c.label for c in list_countdowns(db, scope="current")}
    assert labels == {"finished today", "running from yesterday"}


def test_history_pages_newest_first_and_continues_with_before_id(db, countdowns):
    first = list_countdowns(db, scope="history", limit=10)
    assert [c.label for c in first] == [f"old {i}" for i in range(24, 14, -1)]
    second = list_countdowns(db, scope="history", limit=100, before_id=first[-1].id)
    assert [c.label for c in second] == [f"old {i}" for i in range(14, -1, -1)]


def test_without_limit_everything_as_before(db, countdowns):
    assert len(list_countdowns(db)) == 27


def test_bonuses_split_today_and_history(db):
    today = start_of_today_utc_naive()
    db.add_all([CoinBonus(child_id="child1", amount=1, time_band="08:00", created_at=today - timedelta(days=1, minutes=i))
                for i in range(15)] + [CoinBonus(child_id="child1", amount=2, time_band="08:00", created_at=today + timedelta(hours=2))])
    db.commit()

    assert [b.amount for b in list_bonuses(db, scope="current")] == [2]
    page = list_bonuses(db, scope="history", limit=11)
    assert len(page) == 11 and all(b.created_at < today for b in page)
    rest = list_bonuses(db, scope="history", limit=100, before_id=page[-1].id)
    assert len(rest) == 4
    assert len(list_bonuses(db)) == 16
    assert isinstance(page[0].created_at, datetime)
