"""Which Steam account belongs to which kiosk child (ADR-0078).

Chosen in Admin and kept in this module's database. `settings.children` stays the one place the
rest of the module reads: it is filled from here at start and after each change.
"""

import re

from sqlalchemy.orm import Session

from app.core.config import SteamChildConfig, settings
from app.models import ChildLink, DailyBaseline

_ACCOUNT_ID = re.compile(r"7656\d{13}")


class InvalidLinkError(ValueError):
    """Not an account id, or one that already belongs to another child."""


def apply(db: Session) -> None:
    """At start, and after each change."""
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
