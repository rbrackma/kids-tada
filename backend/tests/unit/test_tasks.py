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
    """Each task's own displayed time — a task's own title takes priority over the
    containing list's declared time, so an individually-timed task sorts and
    displays by its own precise time even when grouped under a list with a
    different, coarser time in its title."""

    def test_own_title_hint_wins_over_list_time(self):
        from app.services.tasks import _start_iso

        task = {"title": "Se coucher à 19h25", "_list_time": "20:00"}

        assert _start_iso(task, date(2026, 9, 6)) == "2026-09-06T19:25:00"

    def test_falls_back_to_list_time_when_title_has_no_hint(self):
        from app.services.tasks import _start_iso

        task = {"title": "Ranger sa chambre", "_list_time": "20:00"}

        assert _start_iso(task, date(2026, 9, 6)) == "2026-09-06T20:00:00"

    def test_falls_back_to_title_hint_when_list_has_no_time(self):
        from app.services.tasks import _start_iso

        task = {"title": "Plus de bruit après 21h", "_list_time": None}

        assert _start_iso(task, date(2026, 9, 6)) == "2026-09-06T21:00:00"

    def test_none_when_neither_title_nor_list_has_a_time(self):
        from app.services.tasks import _start_iso

        task = {"title": "Ranger sa chambre", "_list_time": None}

        assert _start_iso(task, date(2026, 9, 6)) is None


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

        coins_removed, balance, coins_today = undo_task(db, "child1", "evt_a_2026-09-06")

        assert coins_removed == 3
        assert balance == 0
        assert coins_today == 0  # +3 earned today, -3 reversed today (same-day net)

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
