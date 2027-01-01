"""The Schulmanager client against a fake server (httpx.MockTransport)."""

import json

import httpx
import pytest

from app.services.schulmanager_client import (
    FALLBACK_BUNDLE_VERSION,
    SchulmanagerClient,
    SchulmanagerError,
    SchulmanagerLoginError,
    hash_password,
)
from tests import samples


class FakeServer:
    def __init__(self, login_answers=None, calls_answers=None, salt="abc"):
        self.login_answers = list(login_answers or [(200, samples.LOGIN_PARENT)])
        self.calls_answers = list(calls_answers or [])
        self.salt = salt
        self.seen: list[tuple[str, dict, dict]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        self.seen.append((request.url.path, body, dict(request.headers)))
        if request.url.path == "/api/login":
            status, data = self.login_answers.pop(0)
            return httpx.Response(status, json=data)
        if request.url.path == "/api/get-salt":
            return httpx.Response(200, json=self.salt)
        if request.url.path == "/api/calls":
            status, data = self.calls_answers.pop(0)
            return httpx.Response(status, json=data)
        if request.url.path == "/":
            return httpx.Response(200, text='<script type="module" src="/assets/app.js"></script>')
        if request.url.path == "/assets/app.js":
            return httpx.Response(200, text='x={bundleVersion:"1a2b3c4d5e"}')
        return httpx.Response(404)

    def client(self, **kwargs) -> SchulmanagerClient:
        http = httpx.Client(transport=httpx.MockTransport(self.handler))
        return SchulmanagerClient("parent@example.test", "secret", http=http, **kwargs)

    def paths(self) -> list[str]:
        return [path for path, _, _ in self.seen]


def test_login_sends_the_plain_password_and_keeps_the_token():
    server = FakeServer()
    client = server.client()

    client.login()

    _, body, _ = server.seen[0]
    assert body["emailOrUsername"] == "parent@example.test"
    assert body["password"] == "secret"
    assert "hash" not in body
    assert "userId" not in body
    assert client.logged_in


def test_a_refused_plain_login_retries_with_the_salted_hash():
    server = FakeServer(login_answers=[(401, {}), (200, samples.LOGIN_PARENT)])
    client = server.client()

    client.login()

    assert server.paths() == ["/api/login", "/api/get-salt", "/api/login"]
    assert server.seen[2][1]["hash"] == hash_password("secret", "abc")
    assert len(server.seen[2][1]["hash"]) == 1024


def test_wrong_credentials_say_so():
    server = FakeServer(login_answers=[(401, {}), (401, {})])
    with pytest.raises(SchulmanagerLoginError, match="email or password"):
        server.client().login()


def test_a_login_for_several_schools_lists_them():
    answer = {"multipleAccounts": [{"id": 77, "label": "Gymnasium A"}, {"id": 78, "label": "B"}]}
    server = FakeServer(login_answers=[(200, answer)])
    with pytest.raises(SchulmanagerLoginError, match="several schools.*77 \\(Gymnasium A\\)"):
        server.client().login()


def test_the_picked_school_is_sent_as_the_web_app_sends_it():
    """The ids in `multipleAccounts` are accounts: they go back as userId, not institutionId."""
    server = FakeServer()
    server.client(institution_id=78).login()

    _, body, _ = server.seen[0]
    assert (body["userId"], body["institutionId"]) == (78, None)


def test_two_factor_login_is_reported_not_attempted():
    server = FakeServer(login_answers=[(200, {"requireTOTP": True})])
    with pytest.raises(SchulmanagerLoginError, match="two-factor"):
        server.client().login()


def test_a_parent_account_lists_its_children_and_finds_one_by_first_name():
    server = FakeServer()
    client = server.client()
    client.login()

    assert [s["id"] for s in client.students()] == [4711, 4712]
    assert client.find_student("hugo")["id"] == 4712
    assert client.find_student("4711")["firstname"] == "Lena"
    with pytest.raises(SchulmanagerError, match="several students"):
        client.find_student("")
    with pytest.raises(SchulmanagerError, match="No student"):
        client.find_student("Mia")


def test_calls_carry_the_token_and_the_bundle_version_from_the_web_app():
    server = FakeServer(calls_answers=[(200, samples.results([1, 2]))])
    client = server.client()

    assert client.calls([{"moduleName": "m", "endpointName": "e", "parameters": {}}]) == [[1, 2]]

    path, body, headers = server.seen[-1]
    assert path == "/api/calls"
    assert headers["authorization"] == "Bearer header.payload.signature"
    assert body["bundleVersion"] == "1a2b3c4d5e"


def test_the_bundle_version_falls_back_when_the_web_app_cannot_be_read():
    def handler(request):
        if request.url.path == "/":
            return httpx.Response(200, text="<html>nothing</html>")
        return httpx.Response(404)

    client = SchulmanagerClient("x", "y", http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert client.bundle_version() == FALLBACK_BUNDLE_VERSION


def test_an_expired_token_triggers_one_fresh_login():
    server = FakeServer(
        login_answers=[(200, samples.LOGIN_PARENT), (200, samples.LOGIN_PARENT)],
        calls_answers=[(401, {}), (200, samples.results("ok"))],
    )
    client = server.client()

    assert client.calls([{"moduleName": "m", "endpointName": "e"}]) == ["ok"]
    assert server.paths().count("/api/login") == 2


def test_a_refused_token_inside_a_200_answer_triggers_one_fresh_login():
    """What the real server does: HTTP 200, and a 401 in each result."""
    refused = {"results": [{"status": 401, "id": "made-up"}], "systemStatusMessages": []}
    server = FakeServer(
        login_answers=[
            (200, samples.LOGIN_PARENT),
            (200, {**samples.LOGIN_PARENT, "jwt": "a.fresh.token"}),
        ],
        calls_answers=[(200, refused), (200, samples.results("ok"))],
    )
    client = server.client()

    assert client.calls([{"moduleName": "m", "endpointName": "e"}]) == ["ok"]
    assert server.paths().count("/api/login") == 2
    assert server.seen[-1][2]["authorization"] == "Bearer a.fresh.token"


def test_a_call_still_refused_after_a_fresh_login_is_not_tried_forever():
    refused = samples.results("hw", None, statuses=[200, 401])
    server = FakeServer(
        login_answers=[(200, samples.LOGIN_PARENT)] * 2, calls_answers=[(200, refused)] * 2
    )

    homework, grades = server.client().calls(
        [
            {"moduleName": "classbook", "endpointName": "get-homework"},
            {"moduleName": "grades", "endpointName": "get-grading-information-for-student"},
        ]
    )

    assert homework == "hw"
    assert "401" in str(grades)
    assert server.paths().count("/api/login") == 2


def test_one_failed_call_in_a_batch_does_not_lose_the_others():
    server = FakeServer(calls_answers=[(200, samples.results("hw", None, statuses=[200, 403]))])
    client = server.client()

    homework, grades = client.calls(
        [
            {"moduleName": "classbook", "endpointName": "get-homework"},
            {"moduleName": "grades", "endpointName": "get-grading-information-for-student"},
        ]
    )

    assert homework == "hw"
    assert isinstance(grades, SchulmanagerError)
    assert "403" in str(grades)


def test_fetch_asks_for_the_five_reads_in_one_batch():
    server = FakeServer(calls_answers=[(200, samples.results(*([[]] * 5)))])
    client = server.client()
    client.login()
    from datetime import date

    client.fetch(
        samples.STUDENT_LENA,
        date(2026, 9, 4),
        date(2026, 10, 11),
        date(2026, 8, 1),
        date(2027, 7, 31),
    )

    requests = server.seen[-1][1]["requests"]
    assert [(r["moduleName"], r["endpointName"]) for r in requests] == [
        ("classbook", "get-homework"),
        ("schedules", "get-actual-lessons"),
        ("schedules", "get-class-hours"),
        ("grades", "get-grading-information-for-student"),
        ("grades", "poqa"),
    ]
    lessons = requests[1]["parameters"]
    assert lessons["student"]["id"] == 4711
    assert lessons["student"]["classId"] == 301
    assert (lessons["start"], lessons["end"]) == ("2026-09-04", "2026-10-11")
