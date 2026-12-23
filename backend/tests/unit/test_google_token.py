"""Google tokens are encrypted in secrets/, with a key kept beside the database (ADR-0076)."""

import json
import os

import pytest
from google.auth.exceptions import RefreshError

from app.core.config import settings
from app.services import google_token
from app.services.google_token import encrypt_tokens_in_secrets, load_token

TOKEN = {"refresh_token": "made-up-refresh", "client_id": "made-up-id", "client_secret": "made-up-secret",
         "token": "made-up-access", "scopes": ["https://www.googleapis.com/auth/tasks"]}


@pytest.fixture
def folders(tmp_path, monkeypatch):
    secrets, data = tmp_path / "secrets", tmp_path / "data"
    secrets.mkdir()
    data.mkdir()
    monkeypatch.setattr(settings, "secrets_dir", str(secrets))
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{(data / 'kids-tasks.db').as_posix()}")
    return secrets, data


def put(folder, content=None, name="google-api-token-account1.json"):
    path = folder / name
    path.write_text(json.dumps(TOKEN) if content is None else content, encoding="utf-8")
    return path


def test_a_token_is_encrypted_in_place_and_still_opens(folders):
    secrets, data = folders
    path = put(secrets)
    encrypt_tokens_in_secrets()
    assert b"made-up" not in path.read_bytes()
    assert load_token(path) == TOKEN
    # Its key is not in the same folder, and nothing else is left behind.
    assert [p.name for p in secrets.iterdir()] == [path.name]
    assert (data / "google.key").is_file()


def test_google_gets_the_token_through_the_real_library(folders):
    from app.services.gtasks_sync import _credentials

    path = put(folders[0])
    assert _credentials(path).refresh_token == "made-up-refresh"
    assert _credentials(path).refresh_token == "made-up-refresh"  # now from the encrypted file


def test_a_new_token_copied_over_the_old_one_is_taken(folders):
    path = put(folders[0])
    load_token(path)
    put(folders[0], json.dumps({**TOKEN, "refresh_token": "made-up-newer"}))
    assert load_token(path)["refresh_token"] == "made-up-newer"
    assert b"made-up" not in path.read_bytes()


def test_the_key_gone_reads_as_a_refused_token(folders):
    path = put(folders[0])
    load_token(path)
    os.remove(folders[1] / "google.key")
    with pytest.raises(RefreshError):
        load_token(path)
    from app.services.gtasks_sync import connection_state

    assert connection_state(str(path)) == "token_invalid"


def test_what_is_not_a_whole_token_is_left_alone(folders):
    credentials = put(folders[0], '{"installed": {"client_secret": "made-up"}}', "google-api-credentials.json")
    half = put(folders[0], '{"refresh_token": "made-', "google-api-token-half.json")
    encrypt_tokens_in_secrets()
    assert credentials.read_bytes().startswith(b"{")
    assert half.read_bytes().startswith(b"{")


def test_a_token_outside_the_secrets_folder_is_left_alone(folders, tmp_path):
    path = put(tmp_path)
    assert load_token(path) == TOKEN
    assert b"made-up" in path.read_bytes()


def test_a_token_that_cannot_be_encrypted_still_works(folders, monkeypatch):
    path = put(folders[0])
    monkeypatch.setattr(google_token, "_ensure_key", lambda _: (_ for _ in ()).throw(OSError("read-only")))
    assert load_token(path) == TOKEN
    assert b"made-up" in path.read_bytes()
