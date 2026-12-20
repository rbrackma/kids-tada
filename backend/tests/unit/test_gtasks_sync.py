import logging
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

from app.core.config import ChildConfig


def test_validate_google_tasks_access_logs_success(caplog):
    from app.services.gtasks_sync import validate_google_tasks_access

    service = Mock()
    service.tasklists.return_value.list.return_value.execute.return_value = {"items": []}

    with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file") as credentials, patch(
        "app.services.gtasks_sync.build", return_value=service
    ), patch(
        "app.services.gtasks_sync.resolve_secret_file", return_value=Path("google-api-token-account1.json")
    ), caplog.at_level(logging.INFO):
        validate_google_tasks_access("google-api-token-account1.json")

    assert "Google Tasks API access verified" in caplog.text
    assert credentials.call_args.args[1] == ["https://www.googleapis.com/auth/tasks"]
    service.tasklists.return_value.list.assert_called_once_with(maxResults=1)


def test_map_task_lists_to_children_requires_non_empty_exact_prefix():
    from app.services.gtasks_sync import map_task_lists_to_children

    children = [
        ChildConfig("child1", "Child 1", "Child 1 - ", "#f6bf26", "credentials.json", "token.json"),
        ChildConfig("child2", "Child 2", "", "#4285f4", "credentials.json", "token.json"),
    ]
    task_lists = [
        {"id": "child1-chores", "title": "Child 1 - Chores"},
        {"id": "other-chores", "title": "Other - Chores"},
        {"id": "child2-chores", "title": "Child 2 - Chores"},
    ]

    assert map_task_lists_to_children(children, task_lists) == {
        "child1": [{"id": "child1-chores", "title": "Child 1 - Chores"}],
        "child2": [],
    }


def test_map_task_lists_to_children_matches_new_convention_by_parsed_child_name():
    from app.services.gtasks_sync import map_task_lists_to_children

    children = [
        ChildConfig("child1", "Lina", "Lina - ", "#f6bf26", "credentials.json", "token.json"),
        ChildConfig("child2", "Hugo", "Hugo - ", "#4285f4", "credentials.json", "token.json"),
    ]
    task_lists = [
        {"id": "list-1", "title": "LMMJVSD - Lina - Réveil"},
        {"id": "list-2", "title": "LMMJVSD - Hugo - Coucher"},
        # doesn't parse (no day-code segment) — falls back to old prefix matching
        {"id": "list-3", "title": "Lina - Chores"},
    ]

    result = map_task_lists_to_children(children, task_lists)

    assert result == {
        "child1": [task_lists[0], task_lists[2]],
        "child2": [task_lists[1]],
    }


def test_group_children_by_token_keeps_shared_account_together():
    from app.services.gtasks_sync import group_children_by_token

    children = [
        ChildConfig("child1", "Child 1", "Child 1 - ", "#f6bf26", "credentials.json", "shared.json"),
        ChildConfig("child2", "Child 2", "Child 2 - ", "#4285f4", "credentials.json", "shared.json"),
    ]

    assert group_children_by_token(children) == {"shared.json": children}


def test_fetch_tasks_for_children_reads_matching_lists_and_all_pages():
    from app.services.gtasks_sync import fetch_tasks_for_children

    service = Mock()
    service.tasklists.return_value.list.return_value.execute.side_effect = [
        {"items": [{"id": "child1", "title": "Child 1 - Home"}], "nextPageToken": "next"},
        {"items": [{"id": "other", "title": "Shared"}]},
    ]
    service.tasks.return_value.list.return_value.execute.return_value = {
        "items": [{"id": "task-1", "title": "Tidy room"}]
    }
    children = [
        ChildConfig("child1", "Child 1", "Child 1 - ", "#f6bf26", "credentials.json", "shared.json")
    ]

    assert fetch_tasks_for_children(service, children) == {
        "child1": [{
            "id": "task-1", "title": "Tidy room",
            # "Child 1 - Home" doesn't follow "DAYCODE - Childname - Label" (no
            # day-code segment) — falls back to old-style prefix matching, shown
            # every day since there's no day information to filter by.
            "_list_label": "Child 1 - Home", "_list_id": "child1", "_list_title": "Child 1 - Home",
        }]
    }
    service.tasklists.return_value.list.assert_any_call(maxResults=100)
    service.tasklists.return_value.list.assert_any_call(maxResults=100, pageToken="next")
    service.tasks.return_value.list.assert_called_once_with(
        tasklist="child1", maxResults=100, showCompleted=True, showHidden=True
    )


def test_fetch_tasks_for_children_extracts_list_label_from_new_convention():
    from app.services.gtasks_sync import fetch_tasks_for_children

    service = Mock()
    service.tasklists.return_value.list.return_value.execute.return_value = {
        "items": [{"id": "list-1", "title": "LMMJVSD - Lina - Réveil"}]
    }
    service.tasks.return_value.list.return_value.execute.return_value = {
        "items": [{"id": "task-1", "title": "Brosser les dents"}]
    }
    children = [
        ChildConfig("child1", "Lina", "Lina - ", "#f6bf26", "credentials.json", "token.json")
    ]

    result = fetch_tasks_for_children(service, children, today=date(2026, 9, 7))  # a Monday

    assert result == {
        "child1": [{
            "id": "task-1", "title": "Brosser les dents",
            "_list_label": "Réveil", "_list_id": "list-1", "_list_title": "LMMJVSD - Lina - Réveil",
        }]
    }


def test_fetch_tasks_for_children_skips_list_on_an_inactive_weekday():
    from app.services.gtasks_sync import fetch_tasks_for_children

    service = Mock()
    service.tasklists.return_value.list.return_value.execute.return_value = {
        # Active Mon/Tue/Thu/Fri only — no Wednesday.
        "items": [{"id": "list-1", "title": "LM-JV-- - Lina - Devoirs"}]
    }
    service.tasks.return_value.list.return_value.execute.return_value = {
        "items": [{"id": "task-1", "title": "Maths"}]
    }
    children = [
        ChildConfig("child1", "Lina", "Lina - ", "#f6bf26", "credentials.json", "token.json")
    ]

    result = fetch_tasks_for_children(service, children, today=date(2026, 9, 9))  # a Wednesday

    assert result == {"child1": []}
    service.tasks.return_value.list.assert_not_called()


def test_fetch_tasks_for_token_uses_one_tasks_service_for_an_account():
    from app.services.gtasks_sync import fetch_tasks_for_token

    service = Mock()
    children = [
        ChildConfig("child1", "Child 1", "Child 1 - ", "#f6bf26", "credentials.json", "shared.json")
    ]

    with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file") as credentials, patch(
        "app.services.gtasks_sync.build", return_value=service
    ), patch(
        "app.services.gtasks_sync.fetch_tasks_for_children", return_value={"child1": []}
    ) as fetch_tasks:
        assert fetch_tasks_for_token("shared.json", children) == {"child1": []}

    credentials.assert_called_once()
    fetch_tasks.assert_called_once_with(service, children)


def test_fetch_task_lists_for_token_returns_only_matching_list_metadata():
    from app.services.gtasks_sync import fetch_task_lists_for_token

    service = Mock()
    service.tasklists.return_value.list.return_value.execute.return_value = {
        "items": [
            {"id": "list-1", "title": "LMMJVSD - Lina - Réveil"},
            {"id": "list-2", "title": "Unrelated"},
        ]
    }
    children = [
        ChildConfig("child1", "Lina", "Lina - ", "#f6bf26", "credentials.json", "token.json")
    ]

    with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
        "app.services.gtasks_sync.build", return_value=service
    ):
        result = fetch_task_lists_for_token("token.json", children)

    assert result == {"child1": [{"id": "list-1", "title": "LMMJVSD - Lina - Réveil"}]}
    service.tasks.assert_not_called()


def test_complete_google_task_marks_the_remote_task_completed():
    from app.services.gtasks_sync import complete_google_task

    service = Mock()
    service.tasks.return_value.patch.return_value.execute.return_value = {
        "id": "task-1",
        "status": "completed",
    }

    assert complete_google_task(service, "child1-list", "task-1") == {
        "id": "task-1",
        "status": "completed",
    }
    service.tasks.return_value.patch.assert_called_once_with(
        tasklist="child1-list", task="task-1", body={"status": "completed"}
    )


def test_uncomplete_google_task_marks_the_remote_task_needs_action():
    from app.services.gtasks_sync import uncomplete_google_task

    service = Mock()
    service.tasks.return_value.patch.return_value.execute.return_value = {
        "id": "task-1",
        "status": "needsAction",
    }

    assert uncomplete_google_task(service, "child1-list", "task-1") == {
        "id": "task-1",
        "status": "needsAction",
    }
    service.tasks.return_value.patch.assert_called_once_with(
        tasklist="child1-list", task="task-1", body={"status": "needsAction"}
    )


def test_build_service_for_token_builds_from_the_stored_oauth_token():
    from app.services.gtasks_sync import build_service_for_token

    service = Mock()
    with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file") as credentials, patch(
        "app.services.gtasks_sync.build", return_value=service
    ) as build_fn:
        assert build_service_for_token("token.json") is service

    credentials.assert_called_once()
    build_fn.assert_called_once_with("tasks", "v1", credentials=credentials.return_value, cache_discovery=False)

def test_the_tasks_client_is_reused_until_the_token_file_changes(tmp_path):
    import os
    from unittest.mock import MagicMock

    from app.services.gtasks_sync import build_service_for_token

    token = tmp_path / "token.json"
    token.write_text("{}", encoding="utf-8")
    first, second = MagicMock(), MagicMock()
    with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
        "app.services.gtasks_sync.build", side_effect=[first, second]
    ) as build:
        assert build_service_for_token(str(token)) is first
        assert build_service_for_token(str(token)) is first
        assert build.call_count == 1

        stat = token.stat()
        os.utime(token, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))  # re-authorised
        assert build_service_for_token(str(token)) is second
        assert build.call_count == 2


def test_each_thread_gets_its_own_tasks_client(tmp_path):
    import threading
    from unittest.mock import MagicMock

    from app.services.gtasks_sync import build_service_for_token

    token = tmp_path / "token.json"
    token.write_text("{}", encoding="utf-8")
    services = [MagicMock(), MagicMock()]
    seen = []
    with patch("app.services.gtasks_sync.Credentials.from_authorized_user_file"), patch(
        "app.services.gtasks_sync.build", side_effect=services
    ):
        seen.append(build_service_for_token(str(token)))
        other = threading.Thread(target=lambda: seen.append(build_service_for_token(str(token))))
        other.start()
        other.join()
    assert seen == services
