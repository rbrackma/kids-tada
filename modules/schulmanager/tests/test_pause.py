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


def test_the_school_is_asked_once_and_a_login_tried_five_times(db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import homework
    from app.db.session import get_db
    from app.main import app
    from app.services.schulmanager_client import SchulmanagerClient, SchulmanagerLoginError

    syncs, tries = [], []

    def refused(self):
        tries.append(1)
        raise SchulmanagerLoginError("no", "refused")

    monkeypatch.setattr(homework, "sync_all", lambda db: syncs.append(1) or [])
    monkeypatch.setattr(SchulmanagerClient, "login", refused)
    app.dependency_overrides[get_db] = lambda: db
    try:
        web = TestClient(app)
        assert [web.post("/sync").json() for _ in range(3)] == [{"synced": []}] * 3
        body = {"email": "made-up@example.test", "password": "wrong"}
        # Another child id doesn't open five more tries.
        answers = [web.put(f"/admin/logins/child{i}", json=body) for i in range(6)]
    finally:
        app.dependency_overrides.clear()
    assert len(syncs) == 1
    assert [a.status_code for a in answers] == [422] * 5 + [429]
    assert (len(tries), answers[5].json()["detail"]["code"]) == (5, "wait")
