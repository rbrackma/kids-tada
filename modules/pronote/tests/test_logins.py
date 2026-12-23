"""The school logins: tried first, kept encrypted, never shown again (ADR-0071)."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import logins as api
from app.core.config import Settings, settings
from app.db.secret_store import KEY_FILE, EncryptedString
from app.db.session import Base, engine, get_db
from app.models import SchoolLogin
from app.services import logins
from app.services.pronote_client import CredentialsRefusedError

BODY = {
    "url": "https://example.test/pronote/eleve.html",
    "username": "l.made-up",
    "password": "a-made-up-password",
    "type_user": "eleve",
}
ENV = """PRONOTE_CHILD_1_ID=child1
PRONOTE_CHILD_1_NAME=Lina
PRONOTE_CHILD_1_URL=https://example.test/pronote/eleve.html
PRONOTE_CHILD_1_EDUCONNECT_USERNAME=l.made-up
PRONOTE_CHILD_1_EDUCONNECT_PASSWORD=from-env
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

    def fake_login(_url, _username, password, _type_user):
        if password == "wrong":
            raise CredentialsRefusedError("EduConnect rejected the credentials")
        if password == "offline":
            raise ConnectionError("no route")

    monkeypatch.setattr(api, "create_client", fake_login)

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
    assert (child.username, child.password) == (BODY["username"], BODY["password"])
    assert key_file.is_file()

    answer = client.get("/admin/logins")
    assert answer.json()[0]["state"] == "ok"
    file = Path(engine.url.database).read_bytes()
    for secret in (BODY["username"], BODY["password"]):
        assert secret not in answer.text
        assert secret.encode() not in file
        assert secret not in repr(child) or secret == BODY["username"]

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
    env.write_text("PRONOTE_CHILD_1_ID=child1\nPRONOTE_CHILD_1_NAME=Lina\n", encoding="utf-8")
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


def test_the_password_never_follows_a_plain_http_address(client, db):
    answer = client.put("/admin/logins/child1", json=BODY | {"url": "http://example.test/"})
    assert answer.status_code == 422
    assert logins.children(db) == []


def test_a_login_can_be_read_back_on_the_nas(db, capsys):
    """ADR-0080: by a command in the container, never by an endpoint."""
    from app import show_secret

    db.add(SchoolLogin(child_id="child1", username="l.made-up", password="a-made-up-password"))
    db.commit()
    show_secret.main([])
    assert "made-up" not in capsys.readouterr().out
    show_secret.main(["--show"])
    shown = capsys.readouterr().out
    assert "l.made-up" in shown and "a-made-up-password" in shown
