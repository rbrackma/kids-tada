"""The school logins: tried first, kept encrypted, never shown again (ADR-0071)."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.db.secret_store import KEY_FILE, EncryptedString
from app.db.session import Base, engine, get_db
from app.models import SchoolLogin
from app.services import logins
from app.services.schulmanager_client import SchulmanagerClient, SchulmanagerLoginError
from tests import samples

BODY = {"email": "parent@example.test", "password": "a-made-up-password", "student": "4711"}
ENV = """SCHULMANAGER_CHILD_1_ID=child1
SCHULMANAGER_CHILD_1_NAME=Lina
SCHULMANAGER_CHILD_1_EMAIL=parent@example.test
SCHULMANAGER_CHILD_1_PASSWORD=from-env
"""


@pytest.fixture(autouse=True)
def key_file():
    path = Path(settings.secrets_dir) / KEY_FILE
    path.unlink(missing_ok=True)
    yield path
    path.unlink(missing_ok=True)


@pytest.fixture
def client(db, monkeypatch):
    from app import main

    def fake_login(self):
        if self._password == "wrong":
            raise SchulmanagerLoginError("rejected", "refused")
        if self._password == "offline":
            raise ConnectionError("no route")
        self.user = {
            "associatedParents": [
                {"student": samples.STUDENT_LENA},
                {"student": {"id": 4712, "firstname": "Hugo"}},
            ]
        }

    monkeypatch.setattr(SchulmanagerClient, "login", fake_login)

    main.app.dependency_overrides[get_db] = lambda: db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def _use_env(monkeypatch, tmp_path, text: str) -> None:
    env = tmp_path / ".env"
    env.write_text(text, encoding="utf-8")
    old = Settings(_env_file=env)
    children = old.children
    monkeypatch.setattr(type(settings), "children", property(lambda _: children))


def test_a_login_is_kept_encrypted_and_never_answered(client, db, key_file):
    assert client.put("/admin/logins/child1", json=BODY).status_code == 204

    child = logins.child(db, "child1")
    assert (child.email, child.password) == (BODY["email"], BODY["password"])
    assert key_file.is_file()

    answer = client.get("/admin/logins")
    assert answer.json()[0]["state"] == "ok"
    file = Path(engine.url.database).read_bytes()
    for secret in (BODY["email"], BODY["password"]):
        assert secret not in answer.text
        assert secret.encode() not in file
        assert secret not in repr(child) or secret == BODY["email"]

    provider = client.get("/provider").json()
    assert [c["id"] for c in provider["children"]] == ["child1"]


def test_a_refused_login_replaces_nothing(client, db):
    client.put("/admin/logins/child1", json=BODY)

    answer = client.put("/admin/logins/child1", json=BODY | {"password": "wrong"})

    assert (answer.status_code, answer.json()["detail"]["code"]) == (422, "refused")
    assert logins.child(db, "child1").password == BODY["password"]


def test_a_silent_school_is_not_a_wrong_password(client):
    answer = client.put("/admin/logins/child1", json=BODY | {"password": "offline"})
    assert (answer.status_code, answer.json()["detail"]["code"]) == (502, "unreachable")


def test_without_its_folder_nothing_is_kept(client, db, monkeypatch, tmp_path):
    """An older compose.yml doesn't mount it: a key made in the container would be lost."""
    monkeypatch.setattr(type(settings), "secrets_dir", tmp_path / "absent")

    answer = client.put("/admin/logins/child1", json=BODY)

    assert (answer.status_code, answer.json()["detail"]["code"]) == (500, "storage")
    assert logins.children(db) == []


def test_without_the_key_file_admin_asks_again(client, db, key_file):
    client.put("/admin/logins/child1", json=BODY)
    key_file.unlink()
    db.expire_all()

    assert logins.children(db) == []
    assert client.get("/admin/logins").json()[0]["state"] == "broken"
    assert not key_file.exists()  # reading makes no new key


def test_a_login_in_env_moves_once_and_admin_then_decides(client, db, monkeypatch, tmp_path):
    _use_env(monkeypatch, tmp_path, ENV)

    logins.import_from_env(db)
    [login] = client.get("/admin/logins").json()
    assert login["state"] == "ok"
    assert logins.child(db, "child1").name == "Lina"

    client.delete("/admin/logins/child1")
    logins.import_from_env(db)  # the next start, with .env as it was
    assert logins.children(db) == []
    assert client.get("/admin/logins").json()[0]["state"] == "disconnected"


def test_an_older_compose_file_keeps_reading_env(db, monkeypatch, tmp_path):
    _use_env(monkeypatch, tmp_path, ENV)
    monkeypatch.setattr(type(settings), "secrets_dir", tmp_path / "absent")

    logins.import_from_env(db)

    assert db.query(SchoolLogin).count() == 0
    assert logins.child(db, "child1").password == "from-env"


def test_an_emptied_env_block_does_not_stop_the_module(tmp_path):
    env = tmp_path / ".env"
    env.write_text("SCHULMANAGER_CHILD_1_ID=child1\nSCHULMANAGER_CHILD_1_NAME=Lina\n", encoding="utf-8")
    assert Settings(_env_file=env).children == []


def test_every_column_that_sounds_like_a_password_is_encrypted():
    sounds_secret = re.compile(r"password|username|email|secret|token|cookie|api_?key")
    plain = [
        f"{table.name}.{column.name}"
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if sounds_secret.search(column.name) and not isinstance(column.type, EncryptedString)
    ]
    assert plain == []


def test_a_login_with_several_children_asks_which_one(client, db):
    answer = client.put("/admin/logins/child1", json=BODY | {"student": ""})

    assert answer.status_code == 409
    detail = answer.json()["detail"]
    assert detail["code"] == "choose_student"
    assert detail["options"] == [{"id": "4711", "label": "Lena"}, {"id": "4712", "label": "Hugo"}]
    assert logins.children(db) == []


def test_a_new_password_counts_for_the_whole_family(client, db):
    client.put("/admin/logins/child1", json=BODY)
    client.put("/admin/logins/child2", json=BODY | {"student": "4712", "password": "a-new-one"})
    assert {c.password for c in logins.children(db)} == {"a-new-one"}


def test_a_login_can_be_read_back_on_the_nas(db, capsys):
    """ADR-0080: by a command in the container, never by an endpoint."""
    from app import show_secret

    db.add(SchoolLogin(child_id="child1", email="l.made-up", password="a-made-up-password"))
    db.commit()
    show_secret.main([])
    assert "made-up" not in capsys.readouterr().out
    show_secret.main(["--show"])
    shown = capsys.readouterr().out
    assert "l.made-up" in shown and "a-made-up-password" in shown
