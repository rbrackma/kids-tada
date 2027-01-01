"""Each child's Pronote login: entered in Admin, kept encrypted (ADR-0071)."""

from sqlalchemy.orm import Session

from app.core.config import PronoteChildConfig
from app.db.secret_store import ensure_key, forget_key
from app.models import SchoolLogin


def save(db: Session, child: PronoteChildConfig) -> None:
    ensure_key()
    row = db.get(SchoolLogin, child.id) or SchoolLogin(child_id=child.id)
    row.connected = True
    row.url, row.type_user = child.url, child.type_user
    row.username, row.password = child.username, child.password
    db.add(row)
    db.commit()


def _config(row: SchoolLogin) -> PronoteChildConfig | None:
    if not row.connected or row.username is None or row.password is None:
        return None
    return PronoteChildConfig(
        id=row.child_id,
        name=row.child_id,
        url=row.url,
        username=row.username,
        password=row.password,
        type_user=row.type_user,
    )


def children(db: Session) -> list[PronoteChildConfig]:
    """Every child with a login that can be used."""
    rows = db.query(SchoolLogin).order_by(SchoolLogin.child_id).all()
    return [config for row in rows if (config := _config(row)) is not None]


def child(db: Session, child_id: str) -> PronoteChildConfig | None:
    return next((c for c in children(db) if c.id == child_id), None)


def disconnect(db: Session, child_id: str) -> None:
    # The row stays, empty: Admin then says « disconnected ».
    row = db.get(SchoolLogin, child_id) or SchoolLogin(child_id=child_id)
    row.connected = False
    row.username = row.password = None
    db.add(row)
    db.commit()
    if db.query(SchoolLogin).filter(SchoolLogin.connected).count() == 0:
        forget_key()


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
                "url": config.url if config else row.url or "",
                "type_user": config.type_user if config else row.type_user or "eleve",
            }
        )
    return out
