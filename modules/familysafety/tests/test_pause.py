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


def test_microsoft_is_asked_once_and_a_change_shows_at_once(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import admin
    from app.api.deps import get_client
    from app.main import app

    calls = []

    class Microsoft:
        def get_members(self):
            calls.append(1)
            return []

    monkeypatch.setattr(admin.child_links, "set_link", lambda *a: None)
    app.dependency_overrides[get_client] = Microsoft
    try:
        web = TestClient(app)
        for _ in range(3):
            assert web.get("/admin/links").status_code == 200
        assert len(calls) == 1
        assert web.put("/admin/links/child1", json={"account_id": None}).status_code == 200
        web.get("/admin/links")
        assert len(calls) == 2
    finally:
        app.dependency_overrides.clear()


def test_the_time_of_the_question_does_not_make_it_another_question():
    calls = []

    class Client:
        def get_schedule(self, member, now):
            calls.append((member, now))

    reader = module.PausedReader(Client())
    reader.get_schedule("a", 1)
    reader.get_schedule("a", 2)
    reader.get_schedule("b", 2)
    assert calls == [("a", 1), ("b", 2)]
