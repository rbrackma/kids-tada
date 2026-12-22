"""Passwords in the database are useless without the key file (ADR-0069)."""
import re

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app import models
from app.core.config import settings
from app.db.secret_store import (
    KEY_FILE,
    EncryptedString,
    SecretStorageError,
    encrypt_plain_secrets,
    ensure_key,
)
from app.db.session import Base

SECRET = "the-giphy-key-of-this-household"


@pytest.fixture
def secrets(tmp_path, monkeypatch):
    folder = tmp_path / "secrets"
    folder.mkdir()
    monkeypatch.setattr(settings, "secrets_dir", str(folder))
    return folder


@pytest.fixture
def database(tmp_path, secrets):
    engine = create_engine(f"sqlite:///{(tmp_path / 'kids-tasks.db').as_posix()}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def _store(engine):
    with Session(engine) as db:
        db.add(models.GiphyConnection(id="global", api_key=SECRET, refused=False))
        db.commit()


def _read(engine):
    with Session(engine) as db:
        return db.get(models.GiphyConnection, "global").api_key


def test_the_stolen_file_does_not_hold_the_password(tmp_path, secrets, database):
    _store(database)

    assert _read(database) == SECRET
    assert SECRET.encode() not in (tmp_path / "kids-tasks.db").read_bytes()
    assert (secrets / KEY_FILE).is_file()


def test_without_the_key_file_nothing_opens_and_nothing_breaks(secrets, database):
    from app.services.gifs import GiphyKeyRefusedError, _giphy_key, giphy_state

    _store(database)
    (secrets / KEY_FILE).unlink()
    assert _read(database) is None
    assert not (secrets / KEY_FILE).exists()  # reading makes no new key

    ensure_key()  # another key than the one that encrypted it
    assert _read(database) is None
    with Session(database) as db:
        assert giphy_state(db) == "refused"  # Admin asks for the key again
        with pytest.raises(GiphyKeyRefusedError):
            _giphy_key(db)


def test_an_existing_key_file_is_never_replaced(secrets):
    ensure_key()
    before = (secrets / KEY_FILE).read_bytes()
    ensure_key()
    assert (secrets / KEY_FILE).read_bytes() == before


def test_nothing_is_kept_when_the_key_file_cannot_be_used(secrets, database, monkeypatch):
    from app.services import gifs

    (secrets / KEY_FILE).write_text("not a key")
    monkeypatch.setattr(gifs, "search_giphy", lambda *a, **k: [])
    with Session(database) as db:
        with pytest.raises(SecretStorageError):
            gifs.connect_giphy(db, SECRET)
        assert gifs.giphy_state(db) == "not_set"


def test_a_plain_text_password_of_an_older_version_is_encrypted_at_start(tmp_path, database):
    with database.begin() as connection:
        connection.execute(
            text("INSERT INTO giphy_connection (id, api_key, refused) VALUES ('global', :key, 0)"), {"key": SECRET}
        )
    assert SECRET.encode() in (tmp_path / "kids-tasks.db").read_bytes()

    encrypt_plain_secrets(database)
    encrypt_plain_secrets(database)  # the next start changes nothing

    assert _read(database) == SECRET
    assert SECRET.encode() not in (tmp_path / "kids-tasks.db").read_bytes()


def test_every_column_that_sounds_like_a_password_is_encrypted():
    sounds_secret = re.compile(r"password|passwd|secret|token|cookie|credential|api_?key|(^|_)pin($|_)")
    plain = [
        f"{table.name}.{column.name}"
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if sounds_secret.search(column.name) and not isinstance(column.type, EncryptedString)
    ]
    assert plain == []
