"""
Unit tests for the debug reset endpoints (app/api/debug.py).

Called directly as plain functions (bypassing FastAPI's DI, same pattern as
the other service-layer tests) — db is passed explicitly.

To run just this file:
    pytest tests/unit/test_debug.py -v
"""
from datetime import UTC, date, datetime


class TestResetTasks:
    def test_deletes_all_task_occurrences(self, db):
        from app.api.debug import reset_tasks
        from app.models import TaskOccurrence

        db.add(TaskOccurrence(
            id="t1_2026-09-06", child_id="child1", google_task_id="t1",
            occurrence_date=date(2026, 9, 6), title="Test",
            completed_at=datetime.now(UTC),
        ))
        db.commit()

        result = reset_tasks(db)

        assert result == {"deleted": 1}
        assert db.query(TaskOccurrence).count() == 0

    def test_leaves_coin_transactions_untouched(self, db):
        """Resetting tasks and resetting coins are independent (two separate buttons)."""
        from app.api.debug import reset_tasks
        from app.services.coins import award_coin, get_balance

        award_coin(db, "child1", "evt_a_2026-09-06", coin_value=2)
        reset_tasks(db)

        assert get_balance(db, "child1") == 2


class TestResetCoins:
    def test_deletes_all_coin_transactions(self, db, monkeypatch):
        from app.api.debug import reset_coins
        from app.core.config import ChildConfig, settings
        from app.services.coins import award_coin, get_balance

        # Explicit, non-pooled children — independent of whatever COIN_MODE the
        # real .env happens to have (ADR-0013), so this test is deterministic.
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [
            ChildConfig("child1", "child1", "", "#000000", "c.json", "t.json", coin_pool=False),
            ChildConfig("child2", "child2", "", "#000000", "c.json", "t.json", coin_pool=False),
        ])

        award_coin(db, "child1", "evt_a_2026-09-06", coin_value=3)
        award_coin(db, "child2", "evt_b_2026-09-06", coin_value=4)
        assert get_balance(db, "child1") == 3

        result = reset_coins(db)

        assert result == {"deleted": 2}
        assert get_balance(db, "child1") == 0
        assert get_balance(db, "child2") == 0
