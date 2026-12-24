"""The pause on calls to outside services (ADR-0081)."""

import threading
import time

import pytest

from app.services import pause as module


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    return now


def test_one_call_a_minute_and_the_last_answer_meanwhile(clock):
    calls = []
    ask = lambda: module.pause.once("a", lambda: calls.append(1) or len(calls))
    assert [ask(), ask()] == [1, 1]
    clock[0] += 60  # the kiosk's next round
    assert ask() == 2
    assert module.pause.once("b", lambda: "other") == "other"


def test_an_error_is_kept_too(clock):
    """A service that refuses is the last one to ask again and again."""
    calls = []

    def refused():
        calls.append(1)
        raise ValueError("no")

    for _ in range(3):
        with pytest.raises(ValueError, match="no"):
            module.pause.once("a", refused)
    assert len(calls) == 1


def test_many_at_once_make_one_call():
    calls, answers = [], []

    def slow():
        calls.append(1)
        time.sleep(0.1)
        return "answer"

    threads = [threading.Thread(target=lambda: answers.append(module.pause.once("a", slow))) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert (len(calls), answers) == (1, ["answer"] * 20)


def test_what_was_read_before_a_change_is_not_kept(clock):
    def read():
        module.pause.forget()  # a parent saves while the service is still answering
        return "before"

    module.pause.once("a", read)
    assert module.pause.once("a", lambda: "after") == "after"


def test_only_so_many_tries_a_minute(clock):
    assert [module.pause.allow("a", 2) for _ in range(3)] == [True, True, False]
    assert module.pause.allow("b", 2)
    clock[0] += 60
    assert module.pause.allow("a", 2)


def test_google_is_asked_once_whatever_the_number_of_screens(monkeypatch):
    from datetime import date

    from app.core.config import ChildConfig
    from app.services import task_provider

    calls = []
    child = ChildConfig("child1", "Lina", "Lina", "#fff", "token.json")
    task = {"id": "t1", "title": "Teeth", "_list_label": "Evening", "_list_id": "l1"}
    monkeypatch.setattr(task_provider, "fetch_tasks_for_token", lambda *a: calls.append("tasks") or {"child1": [task]})
    monkeypatch.setattr(task_provider, "fetch_task_lists_for_token", lambda *a: calls.append("lists") or {})
    monkeypatch.setattr(task_provider.GoogleTasksProvider, "_update_copy", staticmethod(lambda *a: calls.append("copy")))
    provider, day = task_provider.GoogleTasksProvider(), date(2026, 12, 14)
    for _ in range(3):
        assert [t.title for t in provider.list_tasks(child, day)] == ["Teeth"]
        assert provider.diagnostics(child) == provider.list_groups(child) == []
    assert calls == ["tasks", "copy", "lists"]
    # Another day, or another name for the child, is another question.
    provider.list_tasks(child, date(2026, 12, 15))
    provider.list_tasks(ChildConfig("child1", "Lena", "Lena", "#fff", "token.json"), day)
    assert calls.count("tasks") == 3
