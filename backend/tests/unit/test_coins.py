"""
Unit tests for the coin award service (app/services/coins.py).

Each test class maps to one business rule. Add new test methods inside the
matching class — pytest collects them automatically.

To run just this file:
    pytest tests/unit/test_coins.py -v
"""
from datetime import date

import pytest


class TestOccurrenceIdConvention:
    """The occurrence ID format is deterministic — no DB required (ADR-0003)."""

    def test_format_is_event_id_underscore_date(self):
        occurrence_id = f"abc123_{date(2026, 8, 31)}"
        assert occurrence_id == "abc123_2026-08-31"

    @pytest.mark.parametrize("event_id,date_str", [
        ("evt_abc", "2026-08-31"),
        ("evt_xyz", "2026-09-01"),
        ("recurring_evt", "2026-09-02"),
    ])
    def test_format_is_stable_across_dates(self, event_id, date_str):
        from datetime import date as d
        year, month, day = map(int, date_str.split("-"))
        assert f"{event_id}_{d(year, month, day)}" == f"{event_id}_{date_str}"


class TestAwardCoin:
    """Idempotency rules for coin awards (ADR-0005).

    Enable tests below by removing `pytest.skip(...)` once
    the `db` fixture is active in conftest.py and coins.py is implemented.
    """

    def test_first_award_returns_true(self, db):
        from app.services.coins import award_coin
        result = award_coin(db, "child1", "evt_a_2026-08-31", coin_value=1)
        assert result is True

    def test_duplicate_award_returns_false(self, db):
        from app.services.coins import award_coin
        award_coin(db, "child1", "evt_a_2026-08-31", coin_value=1)
        result = award_coin(db, "child1", "evt_a_2026-08-31", coin_value=1)
        assert result is False

    def test_different_child_same_event_is_independent(self, db):
        """One child's award for an event does not block another child's award for the same event."""
        from app.services.coins import award_coin
        award_coin(db, "child2", "evt_a_2026-08-31", coin_value=1)
        result = award_coin(db, "child1", "evt_a_2026-08-31", coin_value=1)
        assert result is True

    @pytest.mark.parametrize("coin_value", [1, 2, 5])
    def test_custom_coin_value_is_stored(self, db, coin_value):
        from app.services.coins import award_coin, get_balance
        award_coin(db, "child1", f"evt_v{coin_value}_2026-08-31", coin_value=coin_value)
        assert get_balance(db, "child1") == coin_value


class TestSharedCoinMode:
    """Pooled balance aggregation across children who opt in (ADR-0013).

    Each test builds its own explicit children list via monkeypatch rather than
    relying on the real .env — get_balance() reads settings.children directly,
    so this keeps the tests correct regardless of local configuration.
    """

    @staticmethod
    def _child(child_id: str, coin_pool: bool):
        from app.core.config import ChildConfig
        return ChildConfig(child_id, child_id, "", "#000000", "creds.json", "token.json", coin_pool=coin_pool)

    def test_pooled_children_share_one_balance(self, db, monkeypatch):
        from app.core.config import settings
        from app.services.coins import award_coin, get_balance

        monkeypatch.setitem(settings.__pydantic_private__, "_children", [
            self._child("child1", coin_pool=True),
            self._child("child2", coin_pool=True),
        ])

        award_coin(db, "child1", "evt_a_2026-09-06", coin_value=2)
        award_coin(db, "child2", "evt_b_2026-09-06", coin_value=3)

        assert get_balance(db, "child1") == 5
        assert get_balance(db, "child2") == 5

    def test_unpooled_child_is_isolated_from_the_pool(self, db, monkeypatch):
        """A newly-added child kept out of the pool neither draws from it nor feeds it."""
        from app.core.config import settings
        from app.services.coins import award_coin, get_balance

        monkeypatch.setitem(settings.__pydantic_private__, "_children", [
            self._child("child1", coin_pool=True),
            self._child("child2", coin_pool=True),
            self._child("child3", coin_pool=False),
        ])

        award_coin(db, "child1", "evt_a_2026-09-06", coin_value=2)
        award_coin(db, "child2", "evt_b_2026-09-06", coin_value=3)
        award_coin(db, "child3", "evt_c_2026-09-06", coin_value=10)

        assert get_balance(db, "child1") == 5
        assert get_balance(db, "child2") == 5
        assert get_balance(db, "child3") == 10

    def test_default_individual_mode_is_unaffected(self, db, monkeypatch):
        """Sanity check: today's default (no pooling) still holds when no child opts in."""
        from app.core.config import settings
        from app.services.coins import award_coin, get_balance

        monkeypatch.setitem(settings.__pydantic_private__, "_children", [
            self._child("child1", coin_pool=False),
            self._child("child2", coin_pool=False),
        ])

        award_coin(db, "child1", "evt_a_2026-09-06", coin_value=4)
        award_coin(db, "child2", "evt_b_2026-09-06", coin_value=9)

        assert get_balance(db, "child1") == 4
        assert get_balance(db, "child2") == 9


class TestTodaysEarned:
    """Coins gained and lost today, as separate totals — used for the kiosk's
    "coins earned today" figure."""

    @staticmethod
    def _child(child_id: str, coin_pool: bool):
        from app.core.config import ChildConfig
        return ChildConfig(child_id, child_id, "", "#000000", "creds.json", "token.json", coin_pool=coin_pool)

    def test_only_counts_todays_transactions(self, db, monkeypatch):
        from datetime import UTC, datetime, timedelta

        from app.core.config import settings
        from app.models import CoinTransaction
        from app.services.coins import get_todays_earned

        monkeypatch.setitem(settings.__pydantic_private__, "_children", [self._child("child1", coin_pool=False)])

        yesterday = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
        db.add(CoinTransaction(
            child_id="child1", task_occurrence_id="old_evt", amount=7,
            reason="task_completion", created_at=yesterday,
        ))
        db.add(CoinTransaction(
            child_id="child1", task_occurrence_id="new_evt", amount=2, reason="task_completion",
        ))
        db.commit()

        assert get_todays_earned(db, "child1") == (2, 0)

    def test_keeps_a_same_day_reversal_separate_not_netted(self, db, monkeypatch):
        """A same-day loss (undo, penalty, redemption) must not cancel out what
        was earned — the two totals are reported separately so a big loss can't
        make the "gained today" figure look wrong or produce a confusing net
        negative like "-195"."""
        from app.core.config import settings
        from app.models import CoinTransaction
        from app.services.coins import award_coin, get_todays_earned

        monkeypatch.setitem(settings.__pydantic_private__, "_children", [self._child("child1", coin_pool=False)])

        award_coin(db, "child1", "evt_a", coin_value=5)
        db.add(CoinTransaction(
            child_id="child1", task_occurrence_id=None, amount=-2, reason="task_undo",
        ))
        db.commit()

        assert get_todays_earned(db, "child1") == (5, 2)

    def test_respects_pooling(self, db, monkeypatch):
        from app.core.config import settings
        from app.services.coins import award_coin, get_todays_earned

        monkeypatch.setitem(settings.__pydantic_private__, "_children", [
            self._child("child1", coin_pool=True),
            self._child("child2", coin_pool=True),
        ])

        award_coin(db, "child1", "evt_a", coin_value=3)
        award_coin(db, "child2", "evt_b", coin_value=4)

        assert get_todays_earned(db, "child1") == (7, 0)
        assert get_todays_earned(db, "child2") == (7, 0)
