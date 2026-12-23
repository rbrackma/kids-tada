"""The Microsoft sign-in is kept in a file on this module's volume, encrypted (ADR-0076).

The key, `signin.key`, is in the deployment folder (`secrets/familysafety/`), not on the volume, so a copy
of the volume opens nothing. Modules share no code: Steam, Family Safety and Family Link each have
this file.
"""

import logging
import os
import tempfile
import threading
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")

KEY_FILE = "signin.key"
KEY_PROBLEM = (
    "Nothing was saved: the folder for the key that protects it (secrets/familysafety) is missing. "
    "On the NAS, run `git pull`, then start Kids-TaDa again."
)
_key_lock = threading.Lock()
_PREFIX = b"enc1:"  # tells an encrypted file from a plain one, and which way it was encrypted


class SecretStorageError(Exception):
    """The key can't be read or made."""


class SecretUnreadable(ValueError):
    """The file is encrypted and its key is gone, or is another one: sign in again."""


def _key_path() -> Path:
    return Path(settings.secrets_dir) / KEY_FILE


def ensure_key() -> Fernet:
    """The key, made the first time. The folder is never made here: when it's missing, compose.yml is
    an older one that doesn't mount it, and a key made inside the container would be lost with the
    next update."""
    path = _key_path()
    try:
        with _key_lock:
            if not path.is_file():
                # O_EXCL: never over a key that is already there. 0600: for the module's user only.
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(Fernet.generate_key())
                logger.info("Made %s, the key to the sign-in", path)
            return Fernet(path.read_bytes().strip())
    except (OSError, ValueError) as exc:
        raise SecretStorageError(f"Cannot use {path}") from exc


def is_encrypted(path: Path) -> bool:
    return path.read_bytes().startswith(_PREFIX)


def read_secret(path: Path) -> str:
    """FileNotFoundError when there is none, SecretUnreadable when it can't be opened."""
    raw = path.read_bytes()
    if not raw.startswith(_PREFIX):
        return raw.decode("utf-8-sig")
    try:
        return Fernet(_key_path().read_bytes().strip()).decrypt(raw.removeprefix(_PREFIX)).decode()
    except (InvalidToken, OSError, ValueError) as exc:
        raise SecretUnreadable("The key to the saved sign-in is missing or is another one.") from exc


def write_secret(path: Path, value: str, *, renewal: bool = False) -> None:
    """All or nothing: a half-written file would lose the only valid sign-in.

    Without a usable key a new secret is refused. A `renewal` of one that is already in plain text
    stays in plain text instead: refusing it would end a sign-in that works."""
    try:
        data = _PREFIX + ensure_key().encrypt(value.encode())
    except SecretStorageError:
        if not (renewal and path.is_file() and not is_encrypted(path)):
            raise
        data = value.encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".signin-")  # 0600
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def encrypt_existing(*paths: Path) -> None:
    """At start: encrypts what an older version left in plain text. Never stops the module."""
    for path in paths:
        try:
            if path.is_file() and not is_encrypted(path):
                write_secret(path, read_secret(path))
                logger.info("Encrypted %s, which was in plain text", path)
        except SecretStorageError:
            logger.warning("%s stays in plain text. %s", path, "secrets/familysafety is missing: `git pull` on the NAS.")
        except Exception:
            logger.exception("Could not encrypt %s", path)
