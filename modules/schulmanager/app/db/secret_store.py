"""The school logins kept in this module's database are encrypted there (ADR-0071).

The backend's `app/db/secret_store.py` (ADR-0069), kept small: modules share no code. The key that
opens them, `database.key`, is in the deployment folder (`secrets/schulmanager/`), not on this module's
volume, so a copy of the volume gives no password away.
"""

import logging
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String
from sqlalchemy.types import TypeDecorator

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")

KEY_FILE = "database.key"
_PREFIX = "enc1:"  # tells which way a value was encrypted


class SecretStorageError(Exception):
    """The key file can't be read or made. Nothing is stored rather than stored in plain text."""


def _key_path() -> Path:
    return Path(settings.secrets_dir) / KEY_FILE


def ensure_key() -> Fernet:
    """The key, made the first time. The folder is never made here: when it's missing, compose.yml
    is an older one that doesn't mount it, and a key made inside the container would be lost with
    the next update, and every login with it."""
    path = _key_path()
    try:
        if path.is_file():
            return Fernet(path.read_bytes().strip())
        key = Fernet.generate_key()
        # O_EXCL: never over a key that is already there. 0600: for the module's user only.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        logger.info("Made %s, the key to the school logins", path)
        return Fernet(key)
    except (OSError, ValueError) as exc:
        raise SecretStorageError(f"Cannot use {path}") from exc


def forget_key() -> None:
    """With the last login gone it opens nothing. Left there, Admin would think a login is still
    saved once this module is switched off (ADR-0089)."""
    try:
        _key_path().unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("Could not delete %s: %s", _key_path(), exc)


class EncryptedString(TypeDecorator):
    """Encrypted in the database file. Reads as None when it can't be opened (the key file is gone,
    or is another one): the parent then enters the login again."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect) -> str | None:
        return None if value is None else _PREFIX + ensure_key().encrypt(value.encode()).decode()

    def process_result_value(self, value: str | None, dialect) -> str | None:
        if value is None or not value.startswith(_PREFIX):
            return None
        try:
            fernet = Fernet(_key_path().read_bytes().strip())
            return fernet.decrypt(value.removeprefix(_PREFIX)).decode()
        except (InvalidToken, OSError, ValueError):
            return None
