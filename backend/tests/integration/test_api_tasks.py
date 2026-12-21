"""
Integration tests for the task API endpoints.

Uses the FastAPI TestClient (see conftest.py for the `client` fixture).
Google Tasks calls are mocked (same pattern as tests/unit/test_gtasks_sync.py)
so these tests need no real credentials or network access.

To run just this file:
    pytest tests/integration/test_api_tasks.py -v
"""
from datetime import datetime
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import pytest

from app.core.config import settings

# Matches production's _today_local() (app/services/tasks.py) — not date.today(),
# which uses the test runner's own system timezone rather than the household's
# configured one, and would only diverge from production right around midnight.
TODAY = datetime.now(ZoneInfo(settings.timezone)).date()


class MockedChildren:
    """What `mocked_children` yields: the mocked Google Tasks service (for
    asserting on `patch`/`list` calls) plus the raw session factory (for
    regression tests that need to inspect committed rows directly, bypassing
    the API response shape)."""

    def __init__(self, service, session_factory):
        self.service = service
        self.session_factory = session_factory


@pytest.fixture
def mocked_children(monkeypatch):
    """Two children, each with one mapped task list, backed by a mocked Google Tasks service."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app import models  # noqa: F401 — register models on Base before create_all
    from app.core.config import ChildConfig, settings
    from app.db.session import Base, get_db
    from app.main import app

    # StaticPool: TestClient runs the endpoint in a worker thread, and SQLite's
    # default per-thread pooling would otherwise hand that thread a second,
    # empty in-memory database.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    children = [
        ChildConfig("child1", "Child 1", "Child 1 - ", "#f6bf26", "creds.json", "token1.json"),
        ChildConfig("child2", "Child 2", "Child 2 - ", "#4285f4", "creds.json", "token2.json"),
    ]
    monkeypatch.setitem(settings.__pydantic_private__, "_children", children)

    service = Mock()
    service.tasklists.return_value.list.return_value.execute.return_value = {
        "items": [
            {"id": "list1", "title": "Child 1 - Home"},
            {"id": "list2", "title": "Child 2 - Home"},
        ]
    }
    tasks_by_list = {
        "list1": [{"id": "evt_a", "title": "Ranger sa chambre", "status": "needsAction"}],
        "list2": [{"id": "evt_b", "title": "Devoirs", "status": "needsAction"}],
    }

    def tasks_list(**kwargs):
        result = Mock()
        result.execute.return_value = {"items": tasks_by_list.get(kwargs["tasklist"], [])}
        return result

    def tasks_patch(**kwargs):
        # Stateful stand-in for the real Google Tasks backend (ADR-0018):
        # a patch() actually flips the matching task's status, so a
        # subsequent list() call reflects it — same as the real API would.
        tasklist, task_id, new_status = kwargs["tasklist"], kwargs["task"], kwargs["body"]["status"]
        for task in tasks_by_list.get(tasklist, []):
            if task["id"] == task_id:
                task["status"] = new_status
        result = Mock()
        result.execute.return_value = {"id": task_id, "status": new_status}
        return result

    service.tasks.return_value.list.side_effect = tasks_list
    service.tasks.return_value.patch.side_effect = tasks_patch

    with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
        "app.services.gtasks_sync.build", return_value=service
    ):
        yield MockedChildren(service, TestSession)

    app.dependency_overrides.clear()


class TestHealthEndpoint:
    """Works immediately — no models required."""

    def test_health_returns_200(self, client):
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_body(self, client):
        response = client.get("/health")
        assert response.json() == {"status": "ok"}


class TestVersionEndpoint:
    """Works immediately — no models required."""

    def test_version_returns_200(self, client):
        response = client.get("/version")
        assert response.status_code == 200

    def test_version_body_has_expected_keys(self, client):
        body = client.get("/version").json()
        assert set(body) == {"version", "git_sha", "started_at"}


class TestCompleteTaskEndpoint:
    """POST /children/{child_id}/tasks/{occurrence_id}/complete"""

    def test_owner_completes_task_returns_200(self, client, mocked_children):
        occurrence_id = f"evt_a_{TODAY}"
        response = client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        assert response.status_code == 200
        assert response.json() == {"coins_awarded": 1, "balance": 1, "coins_gained_today": 1, "coins_lost_today": 0}

    def test_wrong_child_returns_403(self, client, mocked_children):
        """A child cannot complete another child's task (ADR-0008)."""
        occurrence_id = f"evt_a_{TODAY}"
        response = client.post(f"/children/child2/tasks/{occurrence_id}/complete")
        assert response.status_code == 403

    def test_duplicate_completion_returns_409(self, client, mocked_children):
        occurrence_id = f"evt_a_{TODAY}"
        client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        response = client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        assert response.status_code == 409

    def test_completion_writes_occurrence_and_coin_together(self, client, mocked_children):
        """Regression test: completing a task used to be two separate commits (the
        coin transaction, then the task_occurrence row) — a child could end up with
        the coin but no occurrence row, which made the kiosk show the task reverting
        to not-done a moment later even though the coin had already been paid out.
        Both rows must land in the same transaction."""
        from app.models import CoinTransaction, TaskOccurrence

        occurrence_id = f"evt_a_{TODAY}"
        response = client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        assert response.status_code == 200

        session = mocked_children.session_factory()
        try:
            assert session.query(TaskOccurrence).filter_by(id=occurrence_id).count() == 1
            assert session.query(CoinTransaction).filter_by(task_occurrence_id=occurrence_id).count() == 1
        finally:
            session.close()

    def test_completing_task_marks_the_google_task_completed(self, client, mocked_children):
        """ADR-0018: completion is mirrored onto the real Google Task, best-effort."""
        occurrence_id = f"evt_a_{TODAY}"
        response = client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        assert response.status_code == 200
        mocked_children.service.tasks.return_value.patch.assert_called_once_with(
            tasklist="list1", task="evt_a", body={"status": "completed"}
        )

    def test_completed_task_still_listed_same_day(self, client, mocked_children):
        """The Google-side mirror must not make a just-completed task vanish from
        today's list — it only disappears from Google's own `needsAction` view,
        not from ours (ADR-0018's `_all_google_tasks` fetches every status)."""
        occurrence_id = f"evt_a_{TODAY}"
        client.post(f"/children/child1/tasks/{occurrence_id}/complete")

        response = client.get("/children/child1/tasks")
        assert response.status_code == 200
        tasks = response.json()["tasks"]
        matching = [t for t in tasks if t["id"] == occurrence_id]
        assert len(matching) == 1
        task = matching[0]
        completed_at = task.pop("completed_at")
        assert completed_at is not None
        assert task == {
            "id": occurrence_id, "summary": "Ranger sa chambre", "completed": True,
            "start_iso": None, "section_label": "Child 1 - Home", "section_id": "list1", "order": None,
        }

    def test_stale_google_completed_task_still_appears_and_is_completable(self, client, mocked_children):
        """A task Google already shows `completed` from some earlier, unreset day
        (e.g. its recurrence hasn't advanced it back to `needsAction` on its own)
        must still show up — as pending — on both the kiosk and the parent's
        Admin app, since both read the same `/children/{id}/tasks` endpoint, and
        must still be completable. kids-tada's own local per-day bookkeeping is
        the sole authority for "done today", never Google's own status
        (ADR-0003/ADR-0018) — Google's checkbox is a one-way mirror only."""
        def stale_completed_task_list(**kwargs):
            result = Mock()
            items = (
                [{"id": "evt_a", "title": "Ranger sa chambre", "status": "completed"}]
                if kwargs["tasklist"] == "list1" else []
            )
            result.execute.return_value = {"items": items}
            return result

        mocked_children.service.tasks.return_value.list.side_effect = stale_completed_task_list
        occurrence_id = f"evt_a_{TODAY}"

        response = client.get("/children/child1/tasks")
        assert response.status_code == 200
        tasks = response.json()["tasks"]
        assert [t for t in tasks if t["id"] == occurrence_id] == [{
            "id": occurrence_id, "summary": "Ranger sa chambre", "completed": False,
            "completed_at": None, "start_iso": None, "section_label": "Child 1 - Home", "section_id": "list1",
            "order": None,
        }]

        response = client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        assert response.status_code == 200
        assert response.json() == {"coins_awarded": 1, "balance": 1, "coins_gained_today": 1, "coins_lost_today": 0}

    def test_google_write_back_failure_does_not_block_completion(self, client, mocked_children):
        """A Google Tasks API error on the mirror write must not affect the
        response or the coin award — the local state is authoritative (ADR-0018)."""
        mocked_children.service.tasks.return_value.patch.side_effect = Exception("boom")
        occurrence_id = f"evt_a_{TODAY}"

        response = client.post(f"/children/child1/tasks/{occurrence_id}/complete")

        assert response.status_code == 200
        assert response.json() == {"coins_awarded": 1, "balance": 1, "coins_gained_today": 1, "coins_lost_today": 0}


class TestUncompleteTaskEndpoint:
    """POST /children/{child_id}/tasks/{occurrence_id}/uncomplete"""

    def test_undo_marks_the_google_task_needs_action_again(self, client, mocked_children):
        """ADR-0018: undo mirrors the un-complete onto the real Google Task too."""
        occurrence_id = f"evt_a_{TODAY}"
        client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        mocked_children.service.tasks.return_value.patch.reset_mock()

        response = client.post(f"/children/child1/tasks/{occurrence_id}/uncomplete")

        assert response.status_code == 200
        mocked_children.service.tasks.return_value.patch.assert_called_once_with(
            tasklist="list1", task="evt_a", body={"status": "needsAction"}
        )

    def test_undo_clears_completed_at_from_the_task_list(self, client, mocked_children):
        """A parent's reset must not leave a stale completion time showing —
        the task goes back to pending with no `completed_at` at all."""
        occurrence_id = f"evt_a_{TODAY}"
        client.post(f"/children/child1/tasks/{occurrence_id}/complete")

        response = client.post(f"/children/child1/tasks/{occurrence_id}/uncomplete")
        assert response.status_code == 200

        tasks = client.get("/children/child1/tasks").json()["tasks"]
        task = next(t for t in tasks if t["id"] == occurrence_id)
        assert task["completed"] is False
        assert task["completed_at"] is None

    def test_google_write_back_failure_does_not_block_undo(self, client, mocked_children):
        occurrence_id = f"evt_a_{TODAY}"
        client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        mocked_children.service.tasks.return_value.patch.side_effect = Exception("boom")

        response = client.post(f"/children/child1/tasks/{occurrence_id}/uncomplete")

        assert response.status_code == 200
        assert response.json() == {"coins_removed": 1, "balance": 0, "coins_gained_today": 1, "coins_lost_today": 1}


class TestListCompliance:
    """GET /children/{child_id}/tasks also reports DAYCODE-convention (ADR-0019)
    issues for lists still matched via the old prefix fallback, so the kiosk
    and Admin can nudge the parent to update them."""

    def test_old_format_list_is_flagged_non_compliant(self, client, mocked_children):
        response = client.get("/children/child1/tasks")

        assert response.status_code == 200
        assert response.json()["list_issues"] == [{
            "list_title": "Child 1 - Home",
            "reason": (
                "Cette liste ne commence pas par le code des 7 jours (Lundi à "
                "Dimanche). Le format attendu est « CODEJOURS - Prénom - Nom de "
                "la tâche », par exemple « LM-JV-- - Lina - Ranger sa chambre »."
            ),
            "suggestion": "LMMJVSD - Child 1 - Home",
            "code": "no_day_code",
            "params": {},
        }]

    def test_compliant_list_has_no_issues(self, client, mocked_children):
        mocked_children.service.tasklists.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "list1", "title": "LMMJVSD - Child 1 - Home"}]
        }

        response = client.get("/children/child1/tasks")

        assert response.status_code == 200
        assert response.json()["list_issues"] == []


class TestCompleteAgainAfterAnUndo:
    """A parent undoes a mistaken tick; the child then really does the task and ticks again.

    That second tick must earn the coin again and stay done. It used to answer 409 (the coin
    row from the first tick still held the unique key), so the kiosk showed the celebration
    with no coin, and a refresh later the task reverted to not-done — which let the child
    tap it again, for nothing, indefinitely.
    """

    def occurrence(self):
        return f"evt_a_{TODAY}"

    def tick(self, client):
        return client.post(f"/children/child1/tasks/{self.occurrence()}/complete")

    def undo(self, client):
        return client.post(f"/children/child1/tasks/{self.occurrence()}/uncomplete")

    def test_the_second_tick_earns_the_coin_again(self, client, mocked_children):
        assert self.tick(client).status_code == 200
        assert self.undo(client).status_code == 200

        again = self.tick(client)

        assert again.status_code == 200
        assert again.json() == {
            "coins_awarded": 1,
            "balance": 1,  # earned, reversed, earned again
            "coins_gained_today": 2,
            "coins_lost_today": 1,
        }

    def test_the_task_stays_done_after_the_second_tick(self, client, mocked_children):
        self.tick(client)
        self.undo(client)
        self.tick(client)

        tasks = client.get("/children/child1/tasks").json()["tasks"]
        task = next(t for t in tasks if t["id"] == self.occurrence())

        assert task["completed"] is True
        assert task["completed_at"] is not None

    def test_a_third_tap_is_still_a_duplicate(self, client, mocked_children):
        self.tick(client)
        self.undo(client)
        self.tick(client)

        assert self.tick(client).status_code == 409

    def test_it_can_be_undone_and_redone_again_and_again(self, client, mocked_children):
        self.tick(client)
        for _ in range(3):
            assert self.undo(client).status_code == 200
            assert self.tick(client).status_code == 200

        tasks = client.get("/children/child1/tasks").json()["tasks"]
        assert next(t for t in tasks if t["id"] == self.occurrence())["completed"] is True
        # one last undo shows what is left: nothing, so it was paid once per tick and
        # reversed once per undo, never stacked up
        assert self.undo(client).json()["balance"] == 0

    def test_the_second_undo_takes_back_the_second_coin_not_the_first(self, client, mocked_children):
        self.tick(client)
        self.undo(client)
        self.tick(client)

        second_undo = self.undo(client)

        assert second_undo.status_code == 200
        assert second_undo.json()["balance"] == 0

    def test_the_google_task_is_completed_again_too(self, client, mocked_children):
        self.tick(client)
        self.undo(client)
        mocked_children.service.tasks.return_value.patch.reset_mock()

        self.tick(client)

        mocked_children.service.tasks.return_value.patch.assert_called_once_with(
            tasklist="list1", task="evt_a", body={"status": "completed"}
        )

    def test_two_taps_at_once_after_an_undo_still_pay_only_one_coin(self, client, mocked_children):
        """The unique key remains the gate: a double tap right after an undo is one coin, not two."""
        self.tick(client)
        self.undo(client)

        first = self.tick(client)
        second = self.tick(client)

        assert (first.status_code, second.status_code) == (200, 409)
        # had both been paid, undoing one would still leave a coin behind
        assert self.undo(client).json()["balance"] == 0

    def test_only_the_owner_can_redo_it(self, client, mocked_children):
        self.tick(client)
        self.undo(client)

        wrong = client.post(f"/children/child2/tasks/{self.occurrence()}/complete")

        assert wrong.status_code == 403
        # the refusal changed nothing: the owner can still redo it, once, for one coin
        assert self.tick(client).json()["balance"] == 1
