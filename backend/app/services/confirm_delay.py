"""Strict mode (ADR-0010): how long a tapped task asks « are you sure? » on the kiosk before the child can
confirm it. Each child has their own.

Off until a parent switches it on. The number stays when it is off, so that switching it on again
brings back the parent's own choice.
"""
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.models import ChildConfirmDelay, ConfirmDelaySettings

DEFAULT_SECONDS = 30
MIN_SECONDS, MAX_SECONDS = 3, 300


def confirm_delays(db: Session, child_ids: Iterable[str]) -> dict[str, tuple[bool, int]]:
    """On or off and the seconds, for each child. A child nobody chose for yet has what was set for the
    whole household before each child had their own."""
    before = db.get(ConfirmDelaySettings, "global")
    default = (before.enabled, before.seconds) if before is not None else (False, DEFAULT_SECONDS)
    own = {row.child_id: (row.enabled, row.seconds) for row in db.query(ChildConfirmDelay)}
    return {child_id: own.get(child_id, default) for child_id in child_ids}


def set_confirm_delay(db: Session, child_id: str, enabled: bool, seconds: int) -> None:
    row = db.get(ChildConfirmDelay, child_id)
    if row is None:
        row = ChildConfirmDelay(child_id=child_id)
        db.add(row)
    row.enabled, row.seconds = enabled, seconds
    db.commit()
