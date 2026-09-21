"""
Unit tests for task completion service (app/services/tasks.py).

Business rules under test:
  - Only the task's owner can complete it (ADR-0006, ADR-0008).
  - Completing an already-done task is idempotent (ADR-0005).
  - get_todays_tasks only returns occurrences for today's date.
  - A parent can undo a mistaken completion (ADR-0014).

To run just this file:
    pytest tests/unit/test_tasks.py -v
"""
from datetime import UTC, date, datetime

import pytest


class TestCompleteTask:
    """Permission enforcement and idempotency for task completion."""

    def test_owner_can_complete_their_task(self, db):
        from app.services.tasks import complete_task
        pytest.skip("Covered by test_owner_completes_task_returns_200 in tests/integration/test_api_tasks.py")
        # TODO: seed child1's task, complete as child1 → expect success

    def test_wrong_child_is_rejected(self, db):
        """One child completing another child's task must be refused server-side (ADR-0008)."""
        from app.services.tasks import complete_task
        pytest.skip("Covered by test_wrong_child_returns_403 in tests/integration/test_api_tasks.py")
        # TODO: seed child1's task, complete as child2 → expect PermissionError / 403

    def test_completing_already_done_task_is_idempotent(self, db):
        from app.services.tasks import complete_task
        pytest.skip("Covered by test_duplicate_completion_returns_409 in tests/integration/test_api_tasks.py")
        # TODO: complete once, complete again → no error, no extra coin

    def test_completion_records_timestamp(self, db):
        from app.services.tasks import complete_task
        pytest.skip("Enable after models + tasks.py are implemented")
        # TODO: assert completed_at is set and is close to now()


class TestGetTodaysTasks:
    """Tasks returned must match today's date only."""

    def test_returns_only_todays_occurrences(self, db):
        from app.services.tasks import get_todays_tasks
        pytest.skip("Enable after models + tasks.py are implemented")
        # TODO: seed yesterday's and today's occurrences → only today's returned

    def test_completed_task_is_marked_in_result(self, db):
        from app.services.tasks import complete_task, get_todays_tasks
        pytest.skip("Covered by tests/integration/test_api_tasks.py with Google Tasks mocked")
        # TODO: complete a task, call get_todays_tasks → completed=True in result


class TestStartIso:
    """Each task's own displayed time — the only source is the task's own title
    (ADR-0019 dropped the containing list's declared time entirely; Google
    Tasks has no per-task time field, so there's nothing to fall back to)."""

    def test_uses_own_title_hint(self):
        from app.services.tasks import _start_iso

        task = {"title": "Se coucher à 19h25"}

        assert _start_iso(task, date(2026, 9, 6)) == "2026-09-06T19:25:00"

    def test_none_when_title_has_no_time_hint(self):
        from app.services.tasks import _start_iso

        task = {"title": "Ranger sa chambre"}

        assert _start_iso(task, date(2026, 9, 6)) is None


class TestCompletedAtIso:
    """`completed_at` is stored naive-UTC (like every other timestamp column,
    see `start_of_today_utc_naive`) — this must come back with an explicit UTC
    offset so the kiosk's `new Date()` doesn't misread it as local time."""

    def test_attaches_utc_offset(self):
        from app.services.tasks import _completed_at_iso

        assert _completed_at_iso(datetime(2026, 9, 6, 18, 30, 0)) == "2026-09-06T18:30:00+00:00"

    def test_none_when_not_completed(self):
        from app.services.tasks import _completed_at_iso

        assert _completed_at_iso(None) is None


class TestUndoTask:
    """Undo a mistaken task completion (ADR-0014).

    undo_task() only touches local DB rows (no Google Tasks call), so these
    tests seed a completed occurrence directly rather than going through
    complete_task() — same style as tests/unit/test_debug.py.
    """

    @staticmethod
    def _seed_completed_occurrence(db, child_id: str, occurrence_id: str, google_task_id: str, amount: int):
        from app.models import CoinTransaction, TaskOccurrence

        db.add(TaskOccurrence(
            id=occurrence_id, child_id=child_id, google_task_id=google_task_id,
            occurrence_date=date.today(), title="Test task", completed_at=datetime.now(UTC),  # noqa: DTZ011 - local day boundary, matches production
        ))
        db.add(CoinTransaction(
            child_id=child_id, task_occurrence_id=occurrence_id, amount=amount, reason="task_completion",
        ))
        db.commit()

    def test_reverses_the_exact_original_amount(self, db):
        from app.services.coins import get_balance
        from app.services.tasks import undo_task

        self._seed_completed_occurrence(db, "child1", "evt_a_2026-09-06", "evt_a", amount=3)
        assert get_balance(db, "child1") == 3

        coins_removed, balance, coins_gained_today, coins_lost_today = undo_task(
            db, "child1", "evt_a_2026-09-06"
        )

        assert coins_removed == 3
        assert balance == 0
        assert coins_gained_today == 3  # +3 earned today
        assert coins_lost_today == 3  # -3 reversed today — shown separately, not netted

    def test_marks_the_occurrence_undone_without_deleting_it(self, db):
        from app.models import TaskOccurrence
        from app.services.tasks import undo_task

        self._seed_completed_occurrence(db, "child1", "evt_a_2026-09-06", "evt_a", amount=1)
        undo_task(db, "child1", "evt_a_2026-09-06")

        occurrence = db.query(TaskOccurrence).filter_by(id="evt_a_2026-09-06").first()
        assert occurrence is not None
        assert occurrence.undone_at is not None

    def test_wrong_child_cannot_undo(self, db):
        from app.services.tasks import TaskNotOwnedError, undo_task

        self._seed_completed_occurrence(db, "child1", "evt_a_2026-09-06", "evt_a", amount=1)

        with pytest.raises(TaskNotOwnedError):
            undo_task(db, "child2", "evt_a_2026-09-06")

    def test_double_undo_raises(self, db):
        from app.services.tasks import TaskAlreadyUndoneError, undo_task

        self._seed_completed_occurrence(db, "child1", "evt_a_2026-09-06", "evt_a", amount=1)
        undo_task(db, "child1", "evt_a_2026-09-06")

        with pytest.raises(TaskAlreadyUndoneError):
            undo_task(db, "child1", "evt_a_2026-09-06")

    def test_unknown_occurrence_raises_not_found(self, db):
        from app.services.tasks import TaskNotFoundError, undo_task

        with pytest.raises(TaskNotFoundError):
            undo_task(db, "child1", "does-not-exist")


class TestReviveUndone:
    """Completing again after a parent's undo (ADR-0014).

    The HTTP-level behaviour is in tests/integration/test_api_tasks.py. These pin what a
    sequential request cannot reach: the gate that stops two taps arriving right after an
    undo from both being paid, and what is left in the history afterwards.
    """

    OCCURRENCE = "evt_a_2026-09-06"

    def _seed_undone(self, db):
        from app.services.tasks import undo_task
        from tests.unit.test_tasks import TestUndoTask

        TestUndoTask._seed_completed_occurrence(db, "child1", self.OCCURRENCE, "evt_a", amount=1)
        undo_task(db, "child1", self.OCCURRENCE)

    def _pay_the_second_tap(self, db):
        from app.models import CoinTransaction
        from app.services.tasks import _revive_undone

        _revive_undone(db, "child1", self.OCCURRENCE)
        db.add(CoinTransaction(
            child_id="child1", task_occurrence_id=self.OCCURRENCE, amount=1, reason="task_completion",
        ))
        db.commit()

    def test_the_loser_of_a_double_tap_is_refused_and_leaves_the_winners_coin_alone(self, db):
        from app.models import CoinTransaction
        from app.services.tasks import AlreadyCompletedError, _revive_undone

        self._seed_undone(db)
        self._pay_the_second_tap(db)  # the first of the two taps

        with pytest.raises(AlreadyCompletedError):
            _revive_undone(db, "child1", self.OCCURRENCE)  # the second, working from the same starting point

        attached = db.query(CoinTransaction).filter_by(task_occurrence_id=self.OCCURRENCE).all()
        assert [row.amount for row in attached] == [1]  # the winner's coin is still the one attached

    def test_history_keeps_the_first_coin_the_reversal_and_the_second_coin(self, db):
        from app.models import CoinTransaction

        self._seed_undone(db)
        self._pay_the_second_tap(db)

        amounts = [row.amount for row in db.query(CoinTransaction).order_by(CoinTransaction.id)]
        assert amounts == [1, -1, 1]

    def test_only_the_new_coin_stays_attached_to_the_occurrence(self, db):
        from app.models import CoinTransaction

        self._seed_undone(db)
        self._pay_the_second_tap(db)

        attached = db.query(CoinTransaction).filter_by(task_occurrence_id=self.OCCURRENCE).all()
        assert [row.amount for row in attached] == [1]
