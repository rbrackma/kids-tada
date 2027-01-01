"""Each child's Schulmanager login: entered in Admin, kept encrypted (ADR-0071)."""

from sqlalchemy.orm import Session

from app.core.config import SchulmanagerChildConfig
from app.db.secret_store import ensure_key, forget_key
from app.models import SchoolLogin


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


def _config(row: SchoolLogin) -> SchulmanagerChildConfig | None:
    if not row.connected or row.email is None or row.password is None:
        return None
    return SchulmanagerChildConfig(
        id=row.child_id,
        name=row.child_id,
        email=row.email,
        password=row.password,
        student=row.student,
        institution_id=row.institution_id,
        grade_scale=row.grade_scale,
    )


def children(db: Session) -> list[SchulmanagerChildConfig]:
    """Every child with a login that can be used."""
    rows = db.query(SchoolLogin).order_by(SchoolLogin.child_id).all()
    return [config for row in rows if (config := _config(row)) is not None]


def child(db: Session, child_id: str) -> SchulmanagerChildConfig | None:
    return next((c for c in children(db) if c.id == child_id), None)


def disconnect(db: Session, child_id: str) -> None:
    # The row stays, empty: Admin then says « disconnected ».
    row = db.get(SchoolLogin, child_id) or SchoolLogin(child_id=child_id)
    row.connected = False
    row.email = row.password = None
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
                "grade_scale": config.grade_scale if config else row.grade_scale or "noten",
            }
        )
    return out
