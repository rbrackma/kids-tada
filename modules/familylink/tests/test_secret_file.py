"""The sign-in is encrypted on the volume, with a key outside it (ADR-0076). Made-up values only."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.secret_file import (
    SecretStorageError,
    SecretUnreadable,
    encrypt_existing,
    read_secret,
    write_secret,
)

SECRET = "made-up-secret"


@pytest.fixture
def key_folder():
    """The folder compose.yml mounts, empty before and after."""
    folder = Path(settings.secrets_dir)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    yield folder
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)


@pytest.fixture
def no_key_folder(key_folder):
    """An older compose.yml: the folder isn't mounted."""
    shutil.rmtree(key_folder)


def test_encrypted_on_the_volume_and_the_key_is_elsewhere(tmp_path, key_folder):
    path = tmp_path / "signin"
    write_secret(path, SECRET)
    assert SECRET.encode() not in path.read_bytes()
    assert read_secret(path) == SECRET
    assert [p.name for p in tmp_path.iterdir()] == ["signin"]  # no key, no leftover
    assert [p.name for p in key_folder.iterdir()] == ["signin.key"]


def test_a_plain_file_of_an_older_version_is_encrypted_at_start(tmp_path, key_folder):
    path = tmp_path / "signin"
    path.write_text(SECRET, encoding="utf-8")
    encrypt_existing(path, tmp_path / "never-made")
    assert SECRET.encode() not in path.read_bytes()
    before = path.read_bytes()
    encrypt_existing(path)
    assert path.read_bytes() == before
    assert read_secret(path) == SECRET


def test_another_key_opens_nothing(tmp_path, key_folder):
    path = tmp_path / "signin"
    write_secret(path, SECRET)
    (key_folder / "signin.key").unlink()
    with pytest.raises(SecretUnreadable):
        read_secret(path)
    write_secret(tmp_path / "other", "x")  # makes a new key
    with pytest.raises(SecretUnreadable):
        read_secret(path)


def test_without_the_key_folder_a_new_secret_is_refused(tmp_path, no_key_folder):
    path = tmp_path / "signin"
    with pytest.raises(SecretStorageError):
        write_secret(path, SECRET)
    with pytest.raises(SecretStorageError):
        write_secret(path, SECRET, renewal=True)
    assert not path.exists()


def test_without_the_key_folder_a_working_sign_in_goes_on(tmp_path, no_key_folder):
    path = tmp_path / "signin"
    path.write_text("old", encoding="utf-8")
    encrypt_existing(path)
    assert read_secret(path) == "old"
    with pytest.raises(SecretStorageError):
        write_secret(path, "new")
    write_secret(path, "renewed", renewal=True)
    assert read_secret(path) == "renewed"


def test_the_pasted_cookie_is_encrypted_and_stays_so_when_refreshed(tmp_path, monkeypatch, key_folder, db):
    from app.main import app
    from app.services.cookie_keeper import write_cookie_header
    from app.services.familylink_client import load_cookies

    path = tmp_path / "cookie.txt"
    monkeypatch.setattr(settings, "familylink_module_cookie_file", str(path))
    assert TestClient(app).post("/admin/cookie", json={"cookie": "SAPISID=made-up"}).status_code == 200
    assert b"made-up" not in path.read_bytes()
    assert load_cookies(path) == {"SAPISID": "made-up"}
    write_cookie_header(path, {"SAPISID": "made-up-newer"})
    assert b"made-up" not in path.read_bytes()
    assert load_cookies(path) == {"SAPISID": "made-up-newer"}


def test_the_key_gone_reads_as_an_ended_session(tmp_path, key_folder):
    from app.services.cookie_journal import cookie_names
    from app.services.cookie_keeper import rotate
    from app.services.familylink_client import FamilyLinkAuthError, load_cookies

    path = tmp_path / "cookie.txt"
    write_secret(path, "SAPISID=made-up")
    (key_folder / "signin.key").unlink()
    with pytest.raises(FamilyLinkAuthError):
        load_cookies(path)
    assert cookie_names(path) == ""
    assert rotate(path, opener=None).outcome == "failed"  # Google is never asked


def test_an_older_compose_is_said_and_nothing_is_saved(tmp_path, monkeypatch, no_key_folder, db):
    from app.main import app

    path = tmp_path / "cookie.txt"
    monkeypatch.setattr(settings, "familylink_module_cookie_file", str(path))
    answer = TestClient(app).post("/admin/cookie", json={"cookie": "SAPISID=made-up"})
    assert answer.status_code == 503
    assert not path.exists()


def test_starting_the_module_encrypts_the_old_file(tmp_path, monkeypatch, key_folder):
    from unittest.mock import MagicMock

    from app import main

    path = tmp_path / "signin"
    path.write_text(SECRET, encoding="utf-8")
    monkeypatch.setattr(settings, "familylink_module_cookie_file", str(path))
    monkeypatch.setattr(main, "scheduler", MagicMock())  # no job runs: nothing is asked outside
    with TestClient(main.app):
        pass
    assert SECRET.encode() not in path.read_bytes()
    assert read_secret(path) == SECRET


def test_it_can_be_read_back_on_the_nas(tmp_path, key_folder, monkeypatch, capsys):
    """ADR-0080: by a command in the container, never by an endpoint."""
    from app import show_secret

    monkeypatch.setattr(settings, "familylink_module_cookie_file", str(tmp_path / "signin"))
    show_secret.main([])
    assert "nothing kept" in capsys.readouterr().out
    write_secret(tmp_path / "signin", SECRET)
    show_secret.main([])
    assert SECRET not in capsys.readouterr().out
    show_secret.main(["--show"])
    assert SECRET in capsys.readouterr().out
    next(key_folder.iterdir()).unlink()
    show_secret.main(["--show"])
    assert "can't be opened" in capsys.readouterr().out
