"""Which Steam account belongs to which kiosk child (ADR-0078).

Chosen in Admin and kept in this module's database. `settings.children` stays the one place the
rest of the module reads: it is filled from here at start and after each change. A
`*_CHILD_N_*` block in .env, how it was done before, is taken over once.
"""

import re

from sqlalchemy.orm import Session

from app.core.config import SteamChildConfig, settings
from app.models import ChildLink, DailyBaseline

_ACCOUNT_ID = re.compile(r"7656\d{13}")


class InvalidLinkError(ValueError):
    """Not an account id, or one that already belongs to another child."""


def load(db: Session) -> None:
    """At start: takes over what .env says about a child never seen here, then applies it all."""
    for child in settings.children_from_env():
        if db.get(ChildLink, child.id) is None:
            db.add(ChildLink(
                child_id=child.id, external_id=child.steamid,
            ))
    db.commit()
    apply(db)


def apply(db: Session) -> None:
    rows = db.query(ChildLink).filter(ChildLink.external_id.isnot(None)).order_by(ChildLink.child_id)
    settings.set_children([
        SteamChildConfig(id=r.child_id, steamid=r.external_id) for r in rows
    ])


def set_link(db: Session, child_id: str, external_id: str | None) -> None:
    row = db.get(ChildLink, child_id)
    if (row.external_id if row else None) == external_id:
        return
    if external_id is not None:
        if not _ACCOUNT_ID.fullmatch(external_id):
            raise InvalidLinkError("That is not a Steam account id.")
        if db.query(ChildLink).filter(ChildLink.external_id == external_id).first() is not None:
            raise InvalidLinkError("That account is already another child's.")
    if row is None:
        row = ChildLink(child_id=child_id)
        db.add(row)
    row.external_id = external_id
    # Another account has other running totals: the day starts again from them.
    db.query(DailyBaseline).filter(DailyBaseline.child_id == child_id).delete()
    db.commit()
    apply(db)
