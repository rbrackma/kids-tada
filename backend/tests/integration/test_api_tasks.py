"""
Integration tests for the task API endpoints.

Uses the FastAPI TestClient (see conftest.py for the `client` fixture).
Google Tasks calls are mocked (same pattern as tests/unit/test_gtasks_sync.py)
so these tests need no real credentials or network access.

To run just this file:
    pytest tests/integration/test_api_tasks.py -v
"""
from datetime import date
from unittest.mock import Mock, patch

import pytest

TODAY = date.today()  # noqa: DTZ011 - local day boundary, matches production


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

    @pytest.fixture
    def mocked_children(self, monkeypatch):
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
        monkeypatch.setattr(settings, "_children", children)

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

        service.tasks.return_value.list.side_effect = tasks_list

        with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
            "app.services.gtasks_sync.build", return_value=service
        ):
            yield TestSession

        app.dependency_overrides.clear()

    def test_owner_completes_task_returns_200(self, client, mocked_children):
        occurrence_id = f"evt_a_{TODAY}"
        response = client.post(f"/children/child1/tasks/{occurrence_id}/complete")
        assert response.status_code == 200
        assert response.json() == {"coins_awarded": 1, "balance": 1, "coins_today": 1}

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

        session = mocked_children()
        try:
            assert session.query(TaskOccurrence).filter_by(id=occurrence_id).count() == 1
            assert session.query(CoinTransaction).filter_by(task_occurrence_id=occurrence_id).count() == 1
        finally:
            session.close()
