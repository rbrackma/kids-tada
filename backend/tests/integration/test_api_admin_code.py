"""The 6-digit code of Admin (ADR-0049): what it closes, what stays open, and the ways out."""
import re
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import admin_code_off
from app.api.admin_code import COOKIE, OPEN, is_open
from app.main import app
from app.models import AdminCode, AdminDevice
from app.services import admin_code
from tests.integration.test_api_household import api, db  # noqa: F401 - fixtures

LOCK = "/admin/lock"
CODE, OTHER = "402913", "718205"
CLOSED = "/admin/household/children"
SCREEN = Path(__file__).resolve().parents[3] / "frontend/apps/screen/src"


@pytest.fixture
def locked(api):  # noqa: F811
    """The parent's phone, which has just set the code."""
    assert api.put(LOCK, json={"code": CODE}).status_code == 204
    return api


@pytest.fixture
def stranger(locked):
    return TestClient(app)


def routes():
    return {(method.upper(), path) for path, item in app.openapi()["paths"].items() for method in item}


def test_without_a_code_everything_is_as_before(api):  # noqa: F811
    assert api.get(LOCK).json() == {"enabled": False, "unlocked": True, "wait_seconds": 0}
    assert api.get(CLOSED).status_code == 200


def test_every_route_but_the_open_ones_asks_for_the_code(stranger):
    for method, path in sorted(routes()):
        answer = stranger.request(method, re.sub(r"\{\w+\}", "1", path)) if not is_open(method, path) else None
        if answer is not None:
            assert (answer.status_code, answer.headers.get("X-Error-Code")) == (401, "code_needed"), (method, path)


def test_the_open_routes_exist():
    assert routes() >= OPEN


def test_the_kiosk_calls_only_open_routes():
    """An address the kiosk reads but forgotten in OPEN would empty the wall screen."""
    called = set()
    for file in SCREEN.rglob("*.ts*"):
        if "demo" not in file.parts:
            called |= set(re.findall(r"\$\{(?:API|api)\}(/[^`'\"]*)", file.read_text(encoding="utf-8")))
    assert len(called) > 20
    known = {re.sub(r"\{\w+\}", "X", path) for _, path in OPEN}
    for address in called:
        path = re.sub(r"\$\{(?:query|ids)\b.*", "", address).split("?")[0]
        path = re.sub(r"\$\{[^}]*\}", "X", path)
        assert path in known or any(k.startswith(path.removesuffix("X")) for k in known if path.endswith("/X")), address


def test_the_wall_screen_goes_on_without_the_code(stranger):
    assert stranger.get("/config").status_code == 200
    assert stranger.get("/kiosk/database").status_code == 200


def test_the_right_code_opens_and_is_asked_once(stranger):
    assert stranger.get(LOCK).json()["unlocked"] is False
    answer = stranger.post(f"{LOCK}/open", json={"code": CODE})
    assert answer.status_code == 204
    cookie = answer.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and f"max-age={400 * 86400}" in cookie
    assert stranger.get(CLOSED).status_code == 200
    # Each visit starts the 400 days again.
    again = stranger.get(LOCK)
    assert again.json()["unlocked"] is True and COOKIE in again.headers["set-cookie"]


def test_five_wrong_codes_make_everybody_wait_but_not_the_devices_inside(locked, stranger, db):  # noqa: F811
    for _ in range(admin_code.TRIES):
        assert stranger.post(f"{LOCK}/open", json={"code": OTHER}).status_code == 403
    refused = stranger.post(f"{LOCK}/open", json={"code": CODE})
    assert (refused.status_code, refused.headers["X-Error-Code"]) == (429, "code_wait")
    assert 0 < stranger.get(LOCK).json()["wait_seconds"] <= 900
    assert locked.get(CLOSED).status_code == 200
    db.get(AdminCode, "global").wait_until -= admin_code.WAIT
    db.commit()
    assert stranger.post(f"{LOCK}/open", json={"code": CODE}).status_code == 204


def test_a_new_code_needs_the_old_one_and_signs_the_others_out(locked, stranger):
    stranger.post(f"{LOCK}/open", json={"code": CODE})
    assert locked.put(LOCK, json={"code": OTHER}).status_code == 403
    assert locked.put(LOCK, json={"code": OTHER, "current": "999111"}).status_code == 403
    assert locked.put(LOCK, json={"code": OTHER, "current": CODE}).status_code == 204
    assert locked.get(CLOSED).status_code == 200
    assert stranger.get(CLOSED).status_code == 401


def test_nobody_outside_can_change_or_remove_it(stranger):
    assert stranger.put(LOCK, json={"code": OTHER, "current": CODE}).status_code == 401
    assert stranger.post(f"{LOCK}/off", json={"code": CODE}).status_code == 401


def test_switching_off_needs_the_code(locked):
    assert locked.post(f"{LOCK}/off", json={"code": OTHER}).status_code == 403
    assert locked.post(f"{LOCK}/off", json={"code": CODE}).status_code == 204
    assert TestClient(app).get(CLOSED).status_code == 200


@pytest.mark.parametrize("code", ["12345", "1234567", "12a456", "", "١٢٣٤٥٦"])
def test_only_six_digits(api, code):  # noqa: F811
    assert api.put(LOCK, json={"code": code}).status_code == 422


@pytest.mark.parametrize("code", ["000000", "123456", "987654"])
def test_the_first_ones_anybody_tries_are_refused(api, code):  # noqa: F811
    assert api.put(LOCK, json={"code": code}).headers["X-Error-Code"] == "code_easy"
    assert api.get(LOCK).json()["enabled"] is False


def test_a_forgotten_device_has_to_give_the_code_again(locked, db):  # noqa: F811
    db.query(AdminDevice).one().last_seen -= admin_code.KEEP + timedelta(days=1)
    db.commit()
    assert locked.get(CLOSED).status_code == 401


def test_the_command_on_the_nas_switches_it_off(locked, db, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(admin_code_off, "init_db", lambda: None)
    monkeypatch.setattr(admin_code_off, "SessionLocal", sessionmaker(bind=db.get_bind()))
    assert admin_code_off.main() == 0
    assert "is off" in capsys.readouterr().out
    db.expire_all()
    assert TestClient(app).get(CLOSED).status_code == 200


def test_without_its_key_it_stays_closed(stranger, db, tmp_path):  # noqa: F811
    (tmp_path / "database.key").unlink()
    db.expire_all()
    assert stranger.post(f"{LOCK}/open", json={"code": CODE}).status_code == 403
    assert stranger.get(CLOSED).status_code == 401


def test_neither_the_code_nor_the_cookie_is_in_the_database(locked, db):  # noqa: F811
    kept = "\n".join(db.connection().connection.driver_connection.iterdump())
    assert CODE not in kept and locked.cookies[COOKIE] not in kept
    assert db.get(AdminCode, "global").code_hash not in kept


def test_admin_may_send_the_cookie_and_the_browser_reads_the_reason(stranger):
    answer = stranger.get(CLOSED, headers={"Origin": "http://nas:9999"})
    assert answer.headers["access-control-allow-credentials"] == "true"
    assert answer.headers["access-control-allow-origin"] == "http://nas:9999"
