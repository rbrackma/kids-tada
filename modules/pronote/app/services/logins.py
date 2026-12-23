"""Each child's Pronote login: entered in Admin, kept encrypted (ADR-0071)."""

import logging

from sqlalchemy.orm import Session

from app.core.config import PronoteChildConfig, settings
from app.db.secret_store import SecretStorageError, ensure_key
from app.models import SchoolLogin

logger = logging.getLogger("uvicorn.error")


def save(db: Session, child: PronoteChildConfig) -> None:
    ensure_key()
    row = db.get(SchoolLogin, child.id) or SchoolLogin(child_id=child.id)
    row.connected = True
    row.url, row.type_user = child.url, child.type_user
    row.username, row.password = child.username, child.password
    db.add(row)
    db.commit()


def import_from_env(db: Session) -> None:
    """At start: a login an older set-up left in .env moves here, once. After that .env is not read
    for this child, so Admin always has the last word, "disconnected" included."""
    for child in settings.children:
        if db.get(SchoolLogin, child.id) is not None:
            continue
        try:
            save(db, child)
            logger.info(
                "Moved the login of %s from .env, encrypted. Delete its password from .env now.",
                child.id,
            )
        except SecretStorageError as exc:
            # An older compose.yml: .env keeps working until `git pull`.
            logger.warning("%s: the login of %s is still read from .env", exc, child.id)


def _config(row: SchoolLogin) -> PronoteChildConfig | None:
    if not row.connected or row.username is None or row.password is None:
        return None
    return PronoteChildConfig(
        id=row.child_id,
        name=next((c.name for c in settings.children if c.id == row.child_id), row.child_id),
        url=row.url,
        username=row.username,
        password=row.password,
        type_user=row.type_user,
    )


def children(db: Session) -> list[PronoteChildConfig]:
    """Every child with a login that can be used."""
    rows = db.query(SchoolLogin).order_by(SchoolLogin.child_id).all()
    stored = [config for row in rows if (config := _config(row)) is not None]
    known = {row.child_id for row in rows}
    return stored + [c for c in settings.children if c.id not in known]


def child(db: Session, child_id: str) -> PronoteChildConfig | None:
    return next((c for c in children(db) if c.id == child_id), None)


def disconnect(db: Session, child_id: str) -> None:
    # The row stays, empty: without it, a login still in .env would come back at the next start.
    row = db.get(SchoolLogin, child_id) or SchoolLogin(child_id=child_id)
    row.connected = False
    row.username = row.password = None
    db.add(row)
    db.commit()


def describe(db: Session) -> list[dict]:
    """For Admin: what is connected, never the login itself."""
    usable = {c.id: c for c in children(db)}
    rows = {row.child_id: row for row in db.query(SchoolLogin).all()}
    out = []
    for child_id in sorted({*usable, *rows}):
        row, config = rows.get(child_id), usable.get(child_id)
        state = "ok" if config else "broken" if row and row.connected else "disconnected"
        out.append(
            {
                "child_id": child_id,
                "state": state,
                # Its password is still written in .env, where nothing reads it any more.
                "left_in_env": row is not None and child_id in settings.passwords_in_env,
                "url": config.url if config else row.url or "",
                "type_user": config.type_user if config else row.type_user or "eleve",
            }
        )
    return out
