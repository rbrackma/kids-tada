"""
Unit tests for task completion service (app/services/tasks.py).

Business rules under test:
  - Only the task's owner can complete it (ADR-0006, ADR-0008).
  - Completing an already-done task is idempotent (ADR-0005).
  - get_todays_tasks only returns occurrences for today's date.
  - A parent can undo a mistaken completion (ADR-0014).
  - The task/coin core needs no Google Tasks, mocked or otherwise (ADR-0044): everything
    below runs against FakeTaskProvider. tests/integration/test_api_tasks.py covers the same
    ground once more end to end, through the real GoogleTasksProvider with Google's API mocked.

To run just this file:
    pytest tests/unit/test_tasks.py -v
"""
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.core.config import ChildConfig, settings
from app.services import task_provider
from app.services.task_provider import ListIssue, ProviderTask


def _today() -> date:
    """Matches app.services.tasks._today_local(): the household's configured timezone
    (settings.timezone), not the test runner's own system timezone — see that function's
    own docstring for why `date.today()` would be wrong here."""
    return datetime.now(ZoneInfo(settings.timezone)).date()


class FakeTaskProvider:
    """A task provider that lives entirely in memory — this is the point of ADR-0044's seam:
    the core can be tested without Google Tasks, or any network, at all.
    """

    def __init__(self) -> None:
        self.tasks_by_child: dict[str, list[ProviderTask]] = {}
        self.issues_by_child: dict[str, list[ListIssue]] = {}
        self.completed: list[tuple[str, str]] = []  # (child_id, task_id)
        self.reopened: list[tuple[str, str]] = []
        self.asked_for_today: list[date] = []
        self.raise_on_complete = False
        self.raise_on_reopen = False

    def add_task(self, child_id: str, task_id: str, title: str, section: str = "Chores") -> None:
        self.tasks_by_child.setdefault(child_id, []).append(
            ProviderTask(id=task_id, title=title, section_label=section, section_id=section)
        )

    def list_tasks(self, child: ChildConfig, today: date) -> list[ProviderTask]:
        self.asked_for_today.append(today)
        return list(self.tasks_by_child.get(child.id, []))

    def complete(self, child: ChildConfig, task: ProviderTask) -> None:
        if self.raise_on_complete:
            raise RuntimeError("the provider is unavailable")
        self.completed.append((child.id, task.id))

    def reopen(self, child: ChildConfig, task_id: str) -> None:
        if self.raise_on_reopen:
            raise RuntimeError("the provider is unavailable")
        self.reopened.append((child.id, task_id))

    def diagnostics(self, child: ChildConfig) -> list[ListIssue]:
        return list(self.issues_by_child.get(child.id, []))


@pytest.fixture
def fake_provider(monkeypatch) -> FakeTaskProvider:
    """Installs a FakeTaskProvider as the one get_task_provider() returns. monkeypatch
    restores the real default afterwards even if the test fails — see set_task_provider()'s
    own docstring for why tests reach into the module global rather than call it directly.
    """
    provider = FakeTaskProvider()
    monkeypatch.setattr(task_provider, "_provider", provider)
    return provider


@pytest.fixture
def child1(monkeypatch) -> ChildConfig:
    """One configured child. The Google-specific fields are filled in but never read —
    FakeTaskProvider ignores them, which is the whole point of the seam."""
    child = ChildConfig("child1", "Child 1", "unused-prefix", "#f6bf26", "unused.json", "unused.json")
    monkeypatch.setattr(settings, "_children", [child])
    return child


class TestCompleteTask:
    """Permission enforcement and idempotency for task completion."""

    def test_owner_can_complete_their_task(self, db, fake_provider, child1):
        from app.services.tasks import complete_task

        fake_provider.add_task("child1", "evt_a", "Ranger sa chambre")

        result = complete_task(db, "child1", f"evt_a_{_today()}", coin_value=1)

        assert result == (1, 1, 1, 0)
        assert fake_provider.completed == [("child1", "evt_a")]

    def test_wrong_child_is_rejected(self, db, fake_provider, monkeypatch):
        """One child completing another child's task must be refused server-side (ADR-0008)
        — here, because the task simply isn't among *that* child's own."""
        from app.services.tasks import TaskNotFoundError, complete_task

        child1 = ChildConfig("child1", "Child 1", "p", "#fff", "c.json", "t.json")
        child2 = ChildConfig("child2", "Child 2", "p", "#000", "c.json", "t.json")
        monkeypatch.setattr(settings, "_children", [child1, child2])
        fake_provider.add_task("child1", "evt_a", "Ranger sa chambre")

        with pytest.raises(TaskNotFoundError):
            complete_task(db, "child2", f"evt_a_{_today()}", coin_value=1)

        assert fake_provider.completed == []

    def test_completing_already_done_task_is_idempotent(self, db, fake_provider, child1):
        from app.services.tasks import AlreadyCompletedError, complete_task

        fake_provider.add_task("child1", "evt_a", "Ranger sa chambre")
        occurrence_id = f"evt_a_{_today()}"
        complete_task(db, "child1", occurrence_id, coin_value=1)

        with pytest.raises(AlreadyCompletedError):
            complete_task(db, "child1", occurrence_id, coin_value=1)

        assert fake_provider.completed == [("child1", "evt_a")]  # not paid a second time

    def test_completion_records_timestamp(self, db, fake_provider, child1):
        from app.models import TaskOccurrence
        from app.services.tasks import complete_task

        fake_provider.add_task("child1", "evt_a", "Ranger sa chambre")
        before = datetime.now(UTC)

        complete_task(db, "child1", f"evt_a_{_today()}", coin_value=1)

        occurrence = db.get(TaskOccurrence, f"evt_a_{_today()}")
        assert occurrence.completed_at is not None
        assert before <= occurrence.completed_at.replace(tzinfo=UTC) <= datetime.now(UTC)


class TestGetTodaysTasks:
    """Merging the provider's own tasks with local completion state."""

    def test_asks_the_provider_for_the_same_today_it_builds_occurrence_ids_from(
        self, db, fake_provider, child1
    ):
        """Regression test for exactly what ADR-0044 step 1 fixed: before it, the core
        computed "today" once for its own occurrence ids and the Google fetch recomputed
        it again, independently — two calls a heartbeat apart at local midnight could
        disagree. Now there is one "today", computed once, handed to the provider.
        """
        from app.services.tasks import get_todays_tasks

        get_todays_tasks(db, "child1")

        assert fake_provider.asked_for_today == [_today()]

    def test_a_pending_task_from_the_provider_is_not_completed(self, db, fake_provider, child1):
        from app.services.tasks import get_todays_tasks

        fake_provider.add_task("child1", "evt_a", "Ranger sa chambre", section="Le matin")

        tasks, *_ = get_todays_tasks(db, "child1")

        assert tasks == [{
            "id": f"evt_a_{_today()}", "summary": "Ranger sa chambre", "completed": False,
            "completed_at": None, "start_iso": None, "section_label": "Le matin", "section_id": "Le matin",
        }]

    def test_completed_task_is_marked_in_result(self, db, fake_provider, child1):
        from app.services.tasks import complete_task, get_todays_tasks

        fake_provider.add_task("child1", "evt_a", "Ranger sa chambre")
        complete_task(db, "child1", f"evt_a_{_today()}", coin_value=1)

        tasks, *_ = get_todays_tasks(db, "child1")

        assert tasks[0]["completed"] is True
        assert tasks[0]["completed_at"] is not None

    def test_diagnostics_come_from_the_provider(self, db, fake_provider, child1):
        fake_provider.issues_by_child["child1"] = [
            ListIssue(list_title="Chores", reason="bad format", suggestion="LMMJVSD - Child 1 - Chores")
        ]
        from app.services.tasks import get_todays_tasks

        _, _, _, _, issues = get_todays_tasks(db, "child1")

        assert issues == [{
            "list_title": "Chores", "reason": "bad format", "suggestion": "LMMJVSD - Child 1 - Chores",
        }]


class TestMirrorBestEffort:
    """ADR-0018's "never blocks the caller" contract, enforced by the core itself (ADR-0044)
    on top of whatever a provider promises — the core must not simply trust it.
    """

    def test_a_provider_that_raises_on_complete_does_not_block_the_completion(
        self, db, fake_provider, child1
    ):
        from app.services.tasks import complete_task

        fake_provider.add_task("child1", "evt_a", "Ranger sa chambre")
        fake_provider.raise_on_complete = True

        result = complete_task(db, "child1", f"evt_a_{_today()}", coin_value=1)

        assert result == (1, 1, 1, 0)  # the coin was still paid; the request still succeeded

    def test_a_provider_that_raises_on_reopen_does_not_block_the_undo(self, db, fake_provider, child1):
        from app.services.tasks import complete_task, undo_task

        fake_provider.add_task("child1", "evt_a", "Ranger sa chambre")
        complete_task(db, "child1", f"evt_a_{_today()}", coin_value=1)
        fake_provider.raise_on_reopen = True

        result = undo_task(db, "child1", f"evt_a_{_today()}")

        assert result == (1, 0, 1, 1)


class TestStartIso:
    """Each task's own displayed time — the only source is the task's own title
    (ADR-0019 dropped the containing list's declared time entirely; no provider has
    a per-task time field, so there's nothing else to fall back to)."""

    def test_uses_own_title_hint(self):
        from app.services.tasks import _start_iso

        assert _start_iso("Se coucher à 19h25", date(2026, 9, 6)) == "2026-09-06T19:25:00"

    def test_none_when_title_has_no_time_hint(self):
        from app.services.tasks import _start_iso

        assert _start_iso("Ranger sa chambre", date(2026, 9, 6)) is None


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
