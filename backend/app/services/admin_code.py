"""The 6-digit code of Admin (ADR-0049): optional, asked once per device.

A device that gave the right code gets a long random value in a cookie; here only its SHA-256 is kept.
The code itself is kept as a slow, salted hash, encrypted like every secret (ADR-0069): six digits are
quickly tried out by whoever holds a plain hash.
"""
from __future__ import annotations

import hashlib
import hmac
import itertools
import secrets
import threading
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.secret_store import ensure_key
from app.models import AdminCode, AdminDevice

_ID = "global"
TRIES = 5
WAIT = timedelta(minutes=15)
# Browsers keep no cookie longer than 400 days. Each visit starts them again.
KEEP = timedelta(days=400)

# One attempt at a time: many at once must not get more than TRIES.
_attempts = threading.Lock()


class TooManyTries(Exception):
    pass


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _hash(code: str, salt: bytes) -> str:
    return salt.hex() + ":" + hashlib.scrypt(code.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def is_on(db: Session) -> bool:
    return db.get(AdminCode, _ID) is not None


def too_easy(code: str) -> bool:
    """The first ones anybody tries: 000000, 123456, 654321.

    >>> too_easy("000000"), too_easy("456789"), too_easy("654321"), too_easy("402913")
    (True, True, True, False)
    """
    return len({int(b) - int(a) for a, b in itertools.pairwise(code)}) == 1 and abs(int(code[1]) - int(code[0])) <= 1


def wait_seconds(db: Session) -> int:
    row = db.get(AdminCode, _ID)
    if row is None or row.wait_until is None:
        return 0
    return max(0, int((row.wait_until - _now()).total_seconds()))


def is_right(db: Session, code: str) -> bool:
    """Counts the attempt before looking at it. Raises TooManyTries during the wait."""
    with _attempts:
        row = db.get(AdminCode, _ID, populate_existing=True)
        if row is None:
            return False
        if wait_seconds(db):
            raise TooManyTries
        row.failures += 1
        if row.failures >= TRIES:
            row.failures, row.wait_until = 0, _now() + WAIT
        db.commit()
        # None: its key is gone. Then no code is right; the way out is the command on the NAS.
        kept = row.code_hash
        right = kept is not None and hmac.compare_digest(kept, _hash(code, bytes.fromhex(kept.split(":")[0])))
        if right:
            row.failures, row.wait_until = 0, None
            db.commit()
        return right


def set_code(db: Session, code: str) -> None:
    """A new code. Every device has to give it again."""
    ensure_key()
    with _attempts:
        db.execute(delete(AdminDevice))
        row = db.get(AdminCode, _ID) or AdminCode(id=_ID)
        row.code_hash, row.failures, row.wait_until = _hash(code, secrets.token_bytes(16)), 0, None
        db.add(row)
        db.commit()


def switch_off(db: Session) -> bool:
    """False: there was no code."""
    with _attempts:
        was_on = is_on(db)
        db.execute(delete(AdminDevice))
        db.execute(delete(AdminCode))
        db.commit()
        return was_on


def remember_device(db: Session) -> str:
    """The value for the device's cookie. Devices not seen for longer than a cookie lives are forgotten."""
    value = secrets.token_urlsafe(32)
    db.execute(delete(AdminDevice).where(AdminDevice.last_seen < _now() - KEEP))
    db.add(AdminDevice(fingerprint=_fingerprint(value), last_seen=_now()))
    db.commit()
    return value


def knows(db: Session, value: str | None) -> bool:
    if not value:
        return False
    row = db.get(AdminDevice, _fingerprint(value))
    return row is not None and row.last_seen >= _now() - KEEP


def seen(db: Session, value: str) -> None:
    row = db.get(AdminDevice, _fingerprint(value))
    if row is not None:
        row.last_seen = _now()
        db.commit()
