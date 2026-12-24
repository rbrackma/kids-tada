"""The pause on calls to outside services (ADR-0081)."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_client
from app.core.config import SteamChildConfig
from app.db.session import get_db
from app.main import app
from app.services import pause as module
from tests.conftest import CHILD, use_children
from tests.fakes import FakeSteam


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


def test_steam_is_asked_once_and_a_change_shows_at_once(db, monkeypatch):
    fake = FakeSteam(per_day=[120] * 7)
    reads = []
    real = fake.get_playtime
    fake.get_playtime = lambda steamid: reads.append(steamid) or real(steamid)
    use_children(monkeypatch, SteamChildConfig(id="child1", steamid=CHILD))
    app.dependency_overrides[get_client] = lambda: fake
    app.dependency_overrides[get_db] = lambda: db
    try:
        web = TestClient(app)
        for _ in range(3):
            assert web.get("/people/child1/today").json()["limit_minutes"] == 120
            web.get("/people/child1/schedule")
        assert len(reads) == 1  # both screens show the same reading
        web.post("/admin/login/poll")  # no sign-in going on: changes nothing
        web.put("/people/child1/today", json={"minutes": 5000})  # refused: changes nothing
        web.get("/people/child1/today")
        assert len(reads) == 1
        assert web.put("/people/child1/today", json={"minutes": 90}).json()["today"]["minutes"] == 90
        assert web.get("/people/child1/today").json()["limit_minutes"] == 90
    finally:
        app.dependency_overrides.clear()
