"""Passwords and keys kept in the database are encrypted there (ADR-0069).

The key that opens them is a file of its own, `database.key` in SECRETS_DIR: another folder than the
database's volume, so a stolen or shared database file, or a backup of it, gives nothing away. The file
is made by itself the first time something has to be encrypted.

Give the type `EncryptedString` to any column holding a password, key, token or cookie, and call
`ensure_key()` before accepting one. `tests/unit/test_secret_store.py` fails on such a column without it.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Engine, String, inspect, text
from sqlalchemy.types import TypeDecorator

from app.core.config import resolve_secret_file, settings

logger = logging.getLogger("uvicorn.error")

KEY_FILE = "database.key"
_PREFIX = "enc1:"  # tells an encrypted value from a plain one, and which way it was encrypted


class SecretStorageError(Exception):
    """The key file can't be read or made. Nothing is stored rather than stored in plain text."""


def _load_key() -> Fernet | None:
    path = resolve_secret_file(KEY_FILE)
    return None if path is None else Fernet(path.read_bytes().strip())


def ensure_key() -> Fernet:
    try:
        if (existing := _load_key()) is not None:
            return existing
        # As resolve_secret_file: a backend started from backend/ uses the repository's folder.
        folder = next(
            (f for f in (Path(settings.secrets_dir), Path("..") / settings.secrets_dir) if f.is_dir()),
            Path(settings.secrets_dir),
        )
        folder.mkdir(parents=True, exist_ok=True)
        key = Fernet.generate_key()
        # O_EXCL: never over a key that is already there. 0600: for the backend's user only.
        fd = os.open(folder / KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        logger.info("Made %s, the key to the passwords kept in the database", folder / KEY_FILE)
        return Fernet(key)
    except (OSError, ValueError) as exc:
        raise SecretStorageError(f"Cannot use {KEY_FILE} in {settings.secrets_dir}/") from exc


def _encrypt(value: str) -> str:
    return _PREFIX + ensure_key().encrypt(value.encode()).decode()


class EncryptedString(TypeDecorator):
    """A string encrypted in the database file. Reads as None when it can't be opened: the key file is
    gone or another one (a database restored without it), and the parent has to enter the value again."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect) -> str | None:
        return None if value is None else _encrypt(value)

    def process_result_value(self, value: str | None, dialect) -> str | None:
        if value is None or not value.startswith(_PREFIX):
            return None
        try:
            fernet = _load_key()
            return None if fernet is None else fernet.decrypt(value.removeprefix(_PREFIX)).decode()
        except (InvalidToken, OSError, ValueError):
            return None


def encrypt_plain_secrets(engine: Engine) -> None:
    """At start: encrypts what an older version left in plain text, then rewrites the file, because
    SQLite keeps old values in its free pages. Never stops the backend from starting."""
    from app.db.session import Base

    changed = False
    try:
        with engine.begin() as connection:
            existing = set(inspect(connection).get_table_names())
            for table in Base.metadata.sorted_tables:
                columns = [c.name for c in table.columns if isinstance(c.type, EncryptedString)]
                if not columns or table.name not in existing:
                    continue
                for name in columns:
                    # Names from our own models, never from outside.
                    rows = connection.execute(text(f'SELECT rowid, "{name}" FROM "{table.name}"')).all()
                    for rowid, value in rows:
                        if value and not value.startswith(_PREFIX):
                            connection.execute(
                                text(f'UPDATE "{table.name}" SET "{name}" = :value WHERE rowid = :rowid'),
                                {"value": _encrypt(value), "rowid": rowid},
                            )
                            changed = True
        if changed:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.execute(text("VACUUM"))
            logger.info("Encrypted the passwords the database held in plain text")
    except Exception:
        logger.exception("Could not encrypt the passwords in the database")
