"""Which Family Link account belongs to which kiosk child (ADR-0078).

Chosen in Admin and kept in this module's database. `settings.children` stays the one place the
rest of the module reads: it is filled from here at start and after each change. A
`*_CHILD_N_*` block in .env, how it was done before, is taken over once.
"""

import json
import re

from sqlalchemy.orm import Session

from app.core.config import FamilyLinkChildConfig, settings
from app.models import ChildLink, Grant

_ACCOUNT_ID = re.compile(r"[A-Za-z0-9-]+")


class LinkBusyError(ValueError):
    """Today's extra time is still to be taken back on the account linked now."""


class InvalidLinkError(ValueError):
    """Not an account id, or one that already belongs to another child."""


def _raised_today(db: Session, child_id: str) -> bool:
    """An app limit still to be put back: that must reach the account it was raised on."""
    return (
        db.query(Grant.reward_id)
        .filter(Grant.child_id == child_id, Grant.app_package.isnot(None), Grant.restored_at.is_(None))
        .first() is not None
    )


def load(db: Session) -> None:
    """At start: takes over what .env says about a child never seen here, then applies it all."""
    for child in settings.children_from_env():
        if db.get(ChildLink, child.id) is None:
            db.add(ChildLink(
                child_id=child.id, external_id=child.person_id,
                devices=json.dumps(child.devices), apps=json.dumps(child.apps),
            ))
    db.commit()
    apply(db)


def apply(db: Session) -> None:
    rows = db.query(ChildLink).filter(ChildLink.external_id.isnot(None)).order_by(ChildLink.child_id)
    settings.set_children([
        FamilyLinkChildConfig(
            id=r.child_id, person_id=r.external_id, devices=json.loads(r.devices), apps=json.loads(r.apps),
        )
        for r in rows
    ])


def set_link(db: Session, child_id: str, external_id: str | None) -> None:
    row = db.get(ChildLink, child_id)
    if (row.external_id if row else None) == external_id:
        return
    if external_id is not None:
        if not _ACCOUNT_ID.fullmatch(external_id):
            raise InvalidLinkError("That is not a Family Link account id.")
        if db.query(ChildLink).filter(ChildLink.external_id == external_id).first() is not None:
            raise InvalidLinkError("That account is already another child's.")
    if row is not None and row.external_id and _raised_today(db, child_id):
        raise LinkBusyError("Extra time given today is taken back after midnight. Change the account tomorrow.")
    if row is None:
        row = ChildLink(child_id=child_id, devices="{}", apps="{}")
        db.add(row)
    row.external_id = external_id
    db.commit()
    apply(db)
