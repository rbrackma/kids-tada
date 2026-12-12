"""
Unit tests for the admin coin adjustment service (app/services/coin_adjustments.py).

Each test builds its own explicit children list via monkeypatch rather than
relying on the real .env, same pattern as tests/unit/test_bonuses.py.

To run just this file:
    pytest tests/unit/test_coin_adjustments.py -v
"""
import pytest


def _children(monkeypatch, coin_pool=False):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "child1", "", "#000000", "c.json", "t.json", coin_pool=coin_pool),
        ChildConfig("child2", "child2", "", "#000000", "c.json", "t.json", coin_pool=coin_pool),
    ])


class TestAdjustCoins:
    def test_positive_amount_increases_balance(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coin_adjustments import adjust_coins

        applied, balance, coins_gained_today, coins_lost_today = adjust_coins(db, "child1", 5)

        assert applied == 5
        assert balance == 5
        assert coins_gained_today == 5
        assert coins_lost_today == 0

    def test_negative_amount_decreases_balance(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coin_adjustments import adjust_coins

        adjust_coins(db, "child1", 10)
        applied, balance, coins_gained_today, coins_lost_today = adjust_coins(db, "child1", -3)

        assert applied == -3
        assert balance == 7
        assert coins_gained_today == 10
        assert coins_lost_today == 3

    def test_balance_can_go_negative(self, db, monkeypatch):
        """A parent can dock more than the child currently has — no floor at zero."""
        _children(monkeypatch)
        from app.services.coin_adjustments import adjust_coins

        _, balance, _, _ = adjust_coins(db, "child1", -3)

        assert balance == -3

    def test_zero_amount_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coin_adjustments import adjust_coins

        with pytest.raises(ValueError):
            adjust_coins(db, "child1", 0)

    def test_unknown_child_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coin_adjustments import adjust_coins
        from app.services.tasks import UnknownChildError

        with pytest.raises(UnknownChildError):
            adjust_coins(db, "ghost", 5)

    def test_default_reason_is_admin_adjustment(self, db, monkeypatch):
        _children(monkeypatch)
        from app.models import CoinTransaction
        from app.services.coin_adjustments import adjust_coins

        adjust_coins(db, "child1", 5)

        row = db.query(CoinTransaction).filter(CoinTransaction.child_id == "child1").one()
        assert row.reason == "admin_adjustment"

    def test_custom_reason_is_stored(self, db, monkeypatch):
        _children(monkeypatch)
        from app.models import CoinTransaction
        from app.services.coin_adjustments import adjust_coins

        adjust_coins(db, "child1", -2, reason="a mordu son frère")

        row = db.query(CoinTransaction).filter(CoinTransaction.child_id == "child1").one()
        assert row.reason == "a mordu son frère"

    def test_pooled_child_moves_the_shared_balance(self, db, monkeypatch):
        """ADR-0013: adjusting one pooled child moves the whole pool's total."""
        _children(monkeypatch, coin_pool=True)
        from app.services.coin_adjustments import adjust_coins
        from app.services.coins import get_balance

        adjust_coins(db, "child1", 5)

        assert get_balance(db, "child1") == 5
        assert get_balance(db, "child2") == 5


class TestAdjustCoinsWhen:
    def test_defaults_to_today(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coin_adjustments import adjust_coins

        _, _, coins_gained_today, coins_lost_today = adjust_coins(db, "child1", 5)

        assert coins_gained_today == 5
        assert coins_lost_today == 0

    def test_yesterday_excludes_it_from_todays_count(self, db, monkeypatch):
        """A backdated adjustment still moves the balance, but doesn't swing the
        kiosk's "+N today" count — avoids confusing/frustrating the kid with a
        change unrelated to what they did today."""
        _children(monkeypatch)
        from app.services.coin_adjustments import adjust_coins
        from app.services.coins import get_balance

        applied, balance, coins_gained_today, coins_lost_today = adjust_coins(
            db, "child1", -5, when="yesterday"
        )

        assert applied == -5
        assert balance == -5
        assert get_balance(db, "child1") == -5
        assert coins_gained_today == 0
        assert coins_lost_today == 0

    def test_yesterday_adjustment_is_backdated(self, db, monkeypatch):
        _children(monkeypatch)
        from app.models import CoinTransaction
        from app.services.coin_adjustments import adjust_coins
        from app.services.coins import start_of_today_utc_naive

        adjust_coins(db, "child1", 5, when="yesterday")

        row = db.query(CoinTransaction).filter(CoinTransaction.child_id == "child1").one()
        assert row.created_at < start_of_today_utc_naive()
