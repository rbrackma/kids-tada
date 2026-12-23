"""Each child's Schulmanager login: entered in Admin, kept encrypted (ADR-0071)."""

import logging

from sqlalchemy.orm import Session

from app.core.config import SchulmanagerChildConfig, settings
from app.db.secret_store import SecretStorageError, ensure_key
from app.models import SchoolLogin

logger = logging.getLogger("uvicorn.error")


def save(db: Session, child: SchulmanagerChildConfig) -> None:
    ensure_key()
    row = db.get(SchoolLogin, child.id) or SchoolLogin(child_id=child.id)
    row.connected = True
    row.email, row.password = child.email, child.password
    row.student, row.institution_id = child.student, child.institution_id
    row.grade_scale = child.grade_scale
    db.add(row)
    # One parent login serves several children: a new password is new for all of them.
    for other in db.query(SchoolLogin).filter(SchoolLogin.child_id != child.id):
        if other.connected and (other.email or "").casefold() == child.email.casefold():
            other.password = child.password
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


def _config(row: SchoolLogin) -> SchulmanagerChildConfig | None:
    if not row.connected or row.email is None or row.password is None:
        return None
    return SchulmanagerChildConfig(
        id=row.child_id,
        name=next((c.name for c in settings.children if c.id == row.child_id), row.child_id),
        email=row.email,
        password=row.password,
        student=row.student,
        institution_id=row.institution_id,
        grade_scale=row.grade_scale,
    )


def children(db: Session) -> list[SchulmanagerChildConfig]:
    """Every child with a login that can be used."""
    rows = db.query(SchoolLogin).order_by(SchoolLogin.child_id).all()
    stored = [config for row in rows if (config := _config(row)) is not None]
    known = {row.child_id for row in rows}
    return stored + [c for c in settings.children if c.id not in known]


def child(db: Session, child_id: str) -> SchulmanagerChildConfig | None:
    return next((c for c in children(db) if c.id == child_id), None)


def disconnect(db: Session, child_id: str) -> None:
    # The row stays, empty: without it, a login still in .env would come back at the next start.
    row = db.get(SchoolLogin, child_id) or SchoolLogin(child_id=child_id)
    row.connected = False
    row.email = row.password = None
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
                "grade_scale": config.grade_scale if config else row.grade_scale or "noten",
            }
        )
    return out
