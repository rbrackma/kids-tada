"""Unit tests for app/services/task_provider.py (ADR-0044, step 1).

GoogleTasksProvider is a thin reshaping of gtasks_sync.py into the TaskProvider shape — these
tests pin that reshaping directly, with the same Google-mocking pattern as
tests/unit/test_gtasks_sync.py. The core's own use of a provider is tested against
FakeTaskProvider instead, in tests/unit/test_tasks.py — that split is the point of the seam.
"""
from datetime import date
from unittest.mock import Mock, patch

import pytest

from app.core.config import ChildConfig


@pytest.fixture(autouse=True)
def restore_default_provider():
    """get_task_provider()/set_task_provider() share one module-level global — make sure a
    test that installs something else can never leak into a test that runs after it.
    """
    from app.services import task_provider

    previous = task_provider._provider
    yield
    task_provider._provider = previous


CHILD = ChildConfig("child1", "Lina", "Lina - ", "#f6bf26", "credentials.json", "token.json")


class TestTheDefaultProvider:
    def test_get_task_provider_follows_the_households_source(self, monkeypatch):
        """ADR-0063: with nothing installed, the source setting picks the provider."""
        from app.services import task_provider
        from app.services.task_provider import (
            BuiltInTaskProvider,
            GoogleTasksProvider,
            get_task_provider,
        )

        monkeypatch.setattr(task_provider, "_provider", None)
        monkeypatch.setattr(task_provider, "current_source", lambda: "google")
        assert isinstance(get_task_provider(), GoogleTasksProvider)
        monkeypatch.setattr(task_provider, "current_source", lambda: "builtin")
        assert isinstance(get_task_provider(), BuiltInTaskProvider)

    def test_set_task_provider_installs_it(self):
        from app.services.task_provider import get_task_provider, set_task_provider

        sentinel = object()
        set_task_provider(sentinel)

        assert get_task_provider() is sentinel


class TestListTasks:
    def test_shapes_the_google_dicts_into_provider_tasks(self):
        from app.services.task_provider import GoogleTasksProvider, ProviderTask

        service = Mock()
        service.tasklists.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "list-1", "title": "Lina - Home"}]
        }
        service.tasks.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "task-1", "title": "Ranger sa chambre"}]
        }

        with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
            "app.services.gtasks_sync.build", return_value=service
        ):
            tasks = GoogleTasksProvider().list_tasks(CHILD, date(2026, 9, 7))

        assert tasks == [
            ProviderTask(id="task-1", title="Ranger sa chambre", section_label="Lina - Home", section_id="list-1")
        ]

    def test_forwards_the_given_today_instead_of_letting_it_be_recomputed(self):
        """The behaviour ADR-0044 step 1 exists for: two independent computations of "today"
        could disagree right at local midnight. There must be exactly one, passed in.
        """
        from app.services.task_provider import GoogleTasksProvider

        with patch("app.services.task_provider.fetch_tasks_for_token", return_value={}) as fetch:
            GoogleTasksProvider().list_tasks(CHILD, date(2026, 9, 9))

        fetch.assert_called_once_with(CHILD.token_file, [CHILD], date(2026, 9, 9))


class TestComplete:
    def test_patches_the_task_completed_using_the_tasks_own_section_id(self):
        from app.services.task_provider import GoogleTasksProvider, ProviderTask

        service = Mock()
        with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
            "app.services.gtasks_sync.build", return_value=service
        ):
            GoogleTasksProvider().complete(
                CHILD, ProviderTask(id="task-1", title="x", section_label="Home", section_id="list-1")
            )

        service.tasks.return_value.patch.assert_called_once_with(
            tasklist="list-1", task="task-1", body={"status": "completed"}
        )

    def test_never_raises_even_when_the_write_fails(self):
        """ADR-0018: the mirror is best-effort. This is the provider's own half of that
        contract — services/tasks.py's _mirror_best_effort is the core's backstop for it.
        """
        from app.services.task_provider import GoogleTasksProvider, ProviderTask

        with patch("app.services.gtasks_sync.build_service_for_token", side_effect=RuntimeError("boom")):
            GoogleTasksProvider().complete(
                CHILD, ProviderTask(id="task-1", title="x", section_label="Home", section_id="list-1")
            )  # must not raise


class TestReopen:
    def test_finds_the_task_by_id_and_patches_it_needs_action(self):
        from app.services.task_provider import GoogleTasksProvider

        service = Mock()
        service.tasklists.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "list-1", "title": "Lina - Home"}]
        }
        service.tasks.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "task-1", "title": "Ranger sa chambre"}]
        }

        with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
            "app.services.gtasks_sync.build", return_value=service
        ):
            GoogleTasksProvider().reopen(CHILD, "task-1")

        service.tasks.return_value.patch.assert_called_once_with(
            tasklist="list-1", task="task-1", body={"status": "needsAction"}
        )

    def test_a_task_that_can_no_longer_be_found_is_only_logged(self, caplog):
        import logging

        from app.services.task_provider import GoogleTasksProvider

        service = Mock()
        service.tasklists.return_value.list.return_value.execute.return_value = {"items": []}

        with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
            "app.services.gtasks_sync.build", return_value=service
        ), caplog.at_level(logging.WARNING):
            GoogleTasksProvider().reopen(CHILD, "task-1")  # must not raise

        assert "Could not find Google Task task-1" in caplog.text
        service.tasks.return_value.patch.assert_not_called()

    def test_does_not_filter_by_any_particular_day(self):
        """An undo has no "which day" of its own to ask for — it has to find the task
        whatever day it happens to be run on, same as before ADR-0044 (see the docstring
        on GoogleTasksProvider.reopen for the accepted quirk this preserves).
        """
        from app.services.task_provider import GoogleTasksProvider

        with patch("app.services.task_provider.fetch_tasks_for_token", return_value={}) as fetch:
            GoogleTasksProvider().reopen(CHILD, "task-1")

        fetch.assert_called_once_with(CHILD.token_file, [CHILD])

    def test_never_raises_even_when_the_write_fails(self):
        from app.services.task_provider import GoogleTasksProvider

        service = Mock()
        service.tasklists.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "list-1", "title": "Lina - Home"}]
        }
        service.tasks.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "task-1", "title": "x"}]
        }
        service.tasks.return_value.patch.side_effect = RuntimeError("boom")

        with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
            "app.services.gtasks_sync.build", return_value=service
        ):
            GoogleTasksProvider().reopen(CHILD, "task-1")  # must not raise


class TestDiagnostics:
    def test_flags_a_non_compliant_list_title(self):
        from app.services.task_provider import GoogleTasksProvider, ListIssue

        service = Mock()
        service.tasklists.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "list-1", "title": "Lina - Home"}]
        }

        with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
            "app.services.gtasks_sync.build", return_value=service
        ):
            issues = GoogleTasksProvider().diagnostics(CHILD)

        assert len(issues) == 1
        assert isinstance(issues[0], ListIssue)
        assert issues[0].list_title == "Lina - Home"

    def test_a_compliant_list_has_no_issues(self):
        from app.services.task_provider import GoogleTasksProvider

        service = Mock()
        service.tasklists.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "list-1", "title": "LMMJVSD - Lina - Home"}]
        }

        with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
            "app.services.gtasks_sync.build", return_value=service
        ):
            assert GoogleTasksProvider().diagnostics(CHILD) == []


class TestGoogleListGroups:
    """`list_groups` (ADR-0046): every one of the child's lists, whatever its days."""

    def test_returns_each_list_with_its_label_and_full_title(self):
        from app.services.task_provider import GoogleTasksProvider, TaskGroup

        child = ChildConfig("child1", "Lina", "Lina", "#fff", "c.json", "t.json")
        lists = {"child1": [
            {"id": "L1", "title": "--M---- - Lina - Mercredi après-midi"},
            {"id": "L2", "title": "Lina - ancienne liste"},
        ]}
        with patch("app.services.task_provider.fetch_task_lists_for_token", return_value=lists):
            groups = GoogleTasksProvider().list_groups(child)

        assert groups == [
            TaskGroup(id="L1", label="Mercredi après-midi", title="--M---- - Lina - Mercredi après-midi"),
            TaskGroup(id="L2", label="Lina - ancienne liste", title="Lina - ancienne liste"),
        ]
