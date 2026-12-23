"""The Google Tasks tokens, encrypted where they are (ADR-0076).

A parent puts a token file in `secrets/`; the first time it is used, its content is encrypted in place.
Here the usual places are swapped: the file is in `secrets/`, so its key, `google.key`, is beside the
database, on the backend's volume. A copy of only one of the two opens nothing.

Only files in `secrets/` are touched, never one a developer keeps elsewhere on their computer.
"""

import json
import logging
import os
import shutil
import tempfile
import threading
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from google.auth.exceptions import RefreshError
from sqlalchemy.engine import make_url

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")

KEY_FILE = "google.key"
_PREFIX = b"enc1:"
_lock = threading.Lock()


class TokenUnreadable(RefreshError):
    """Encrypted, and its key is gone or is another one. For the parent it is a token Google no longer
    accepts: make a new one."""


def _key_path() -> Path | None:
    """Beside the database, so it lasts exactly as long. None for a database that isn't a file."""
    database = make_url(settings.database_url).database
    return None if not database or database == ":memory:" else Path(database).parent / KEY_FILE


def _ensure_key(path: Path) -> Fernet:
    if not path.is_file():
        # O_EXCL: never over a key that is already there. 0600: for the backend's user only.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(Fernet.generate_key())
        logger.info("Made %s, the key to the Google tokens", path)
    return Fernet(path.read_bytes().strip())


def _in_secrets_folder(path: Path) -> bool:
    folders = (Path(settings.secrets_dir), Path("..") / settings.secrets_dir)
    return any(f.is_dir() and path.resolve().parent == f.resolve() for f in folders)


def _encrypt_in_place(path: Path, raw: bytes) -> None:
    """Never stops the backend: a file that can't be encrypted stays as it is, and still works."""
    key_path = _key_path()
    if key_path is None or not _in_secrets_folder(path):
        return
    tmp = None
    try:
        fernet = _ensure_key(key_path)
        data = _PREFIX + fernet.encrypt(raw)
        # The parent has no other copy on the NAS: replaced only once it is known to open again.
        if Fernet(key_path.read_bytes().strip()).decrypt(data.removeprefix(_PREFIX)) != raw:
            raise ValueError("the encrypted copy differs")
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".token-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        # Same owner and rights, so the parent can still copy a new token over it.
        shutil.copymode(path, tmp)
        if hasattr(os, "chown"):
            owner = path.stat()
            os.chown(tmp, owner.st_uid, owner.st_gid)
        os.replace(tmp, path)
        logger.info("Encrypted %s, which was in plain text", path)
    except Exception:
        logger.exception("Could not encrypt %s: it stays in plain text", path)
        if tmp is not None:
            Path(tmp).unlink(missing_ok=True)


def load_token(path: Path) -> dict:
    """The token as Google's library wants it. FileNotFoundError when there is no file."""
    with _lock:
        raw = path.read_bytes()
        if raw.startswith(_PREFIX):
            key_path = _key_path()
            try:
                if key_path is None:
                    raise ValueError("no key")
                raw = Fernet(key_path.read_bytes().strip()).decrypt(raw.removeprefix(_PREFIX))
            except (InvalidToken, OSError, ValueError) as exc:
                logger.error("%s can't be opened: its key %s is missing or is another one. Copy the token "
                             "file from your computer again, or make a new one.", path, key_path)
                raise TokenUnreadable(f"{path.name} can't be opened") from exc
            return json.loads(raw)
        token = json.loads(raw)
        # Only a whole token: not the credentials file, nor one that is still being copied.
        if isinstance(token, dict) and token.get("refresh_token"):
            _encrypt_in_place(path, raw)
        return token


def encrypt_tokens_in_secrets() -> None:
    """At start: every token in `secrets/`, used by a child or not."""
    for folder in (Path(settings.secrets_dir), Path("..") / settings.secrets_dir):
        for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
            try:
                load_token(path)
            except Exception:  # noqa: BLE001 - reported where the token is used
                logger.debug("Skipped %s", path.name)
