"""The sign-in of a switched-off module: kept or erased, by a parent (ADR-0089)."""

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.services import leftovers, modules

SCHULMANAGER = "kids-tada-school-schulmanager"
REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def secrets(monkeypatch, tmp_path):
    """Steam is on, the rest is off; every module has a key."""
    monkeypatch.setenv("COMPOSE_PROFILES", "steam")
    monkeypatch.setattr(settings, "homework_provider_url", "http://kids-tada-school-pronote:8001")
    monkeypatch.setattr(settings, "secrets_dir", str(tmp_path))
    for key in leftovers.KEYS.values():
        (tmp_path / key).parent.mkdir()
        (tmp_path / key).write_text("a-made-up-key")
    return tmp_path


@pytest.fixture
def http(client, monkeypatch, _own_task_lists_database):
    monkeypatch.setattr(modules, "module_statuses", list)
    with Session(_own_task_lists_database) as session:
        app.dependency_overrides[get_db] = lambda: session
        yield client
        app.dependency_overrides.pop(get_db)


def found(db) -> set[str]:
    return {left.container for left in leftovers.find(db)}


def test_only_modules_that_are_off_and_still_have_a_key(db, secrets):
    (secrets / leftovers.KEYS["kids-tada-familylink"]).unlink()
    assert found(db) == {SCHULMANAGER, "kids-tada-familysafety"}


def test_pronote_counts_once_the_kiosk_reads_the_other_school(db, secrets, monkeypatch):
    monkeypatch.setenv("COMPOSE_PROFILES", "steam,schulmanager")
    monkeypatch.setattr(settings, "homework_provider_url", "http://kids-tada-school-schulmanager:8006")
    assert "kids-tada-school-pronote" in found(db)
    assert SCHULMANAGER not in found(db)


def test_when_nothing_says_what_is_on_nothing_is_offered(db, secrets, monkeypatch):
    monkeypatch.delenv("COMPOSE_PROFILES")
    assert leftovers.find(db) == []


def test_erasing_removes_that_key_and_no_other(http, secrets):
    assert http.delete(f"/admin/leftovers/{SCHULMANAGER}").status_code == 204

    left = {p.relative_to(secrets).as_posix() for p in secrets.rglob("*.key")}
    assert left == set(leftovers.KEYS.values()) - {leftovers.KEYS[SCHULMANAGER]}
    assert SCHULMANAGER not in {m["container"] for m in http.get("/admin/leftovers").json()}


@pytest.mark.parametrize("container", ["kids-tada-steam", "kids-tada-backend", "..", "made-up"])
def test_a_module_in_use_or_unknown_loses_nothing(http, secrets, container):
    assert http.delete(f"/admin/leftovers/{container}").status_code in (404, 405, 409)
    assert len(list(secrets.rglob("*.key"))) == len(leftovers.KEYS)


def test_keeping_stops_the_question_but_can_still_be_undone(http, secrets):
    def asked() -> set[str]:
        return {p["container"] for p in http.get("/kiosk/modules").json()["problems"]}

    assert SCHULMANAGER in asked()

    assert http.post(f"/admin/leftovers/{SCHULMANAGER}/keep").status_code == 204

    assert SCHULMANAGER not in asked()
    assert {"container": SCHULMANAGER, "kept": True} in http.get("/admin/leftovers").json()
    assert http.delete(f"/admin/leftovers/{SCHULMANAGER}").status_code == 204


def test_switched_on_again_then_off_it_asks_again(db, secrets, monkeypatch):
    leftovers.keep(db, SCHULMANAGER)
    monkeypatch.setenv("COMPOSE_PROFILES", "steam,schulmanager")
    assert SCHULMANAGER not in found(db)
    monkeypatch.setenv("COMPOSE_PROFILES", "steam")
    assert [left.kept for left in leftovers.find(db) if left.container == SCHULMANAGER] == [False]


def test_the_kiosk_hears_a_code_and_a_guide_only(http, secrets):
    problem = next(p for p in http.get("/kiosk/modules").json()["problems"] if p["container"] == SCHULMANAGER)
    assert problem == {"container": SCHULMANAGER, "docs": "docs/how-to/add-modules.md#remove-one", "code": "sign_in_left"}


def test_each_key_is_where_its_module_keeps_it():
    """A module that renamed its key would leave a sign-in nobody is told about."""
    compose = (REPO / "compose.yml").read_text(encoding="utf-8")
    for key in leftovers.KEYS.values():
        folder, name = key.split("/")
        store = "db/secret_store.py" if name == "database.key" else "services/secret_file.py"
        assert f'KEY_FILE = "{name}"' in (REPO / "modules" / folder / "app" / store).read_text(encoding="utf-8")
        assert f"./secrets/{folder}:/app/secrets/{folder}" in compose
