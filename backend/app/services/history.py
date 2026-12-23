"""Deleting history entries from Admin's lists (ADR-0067).

Every history in Admin can be emptied, one entry or all of it. The rows themselves stay:
Stats are worked out from them, coin balances come from the ledger, and a homework completion
is what stops the same homework from paying twice. So "deleted" means: never listed in Admin
again. A list that also holds text nobody needs any more (superheroes) blanks it at the same time.
"""
from collections.abc import Iterable

from sqlalchemy import String, cast, select
from sqlalchemy.orm import Session

from app.models import HiddenHistoryEntry

BONUS = "bonus"
COUNTDOWN = "countdown"
HOMEWORK = "homework"
SCREEN_TIME = "screen_time"


class HistoryEntryInUseError(Exception):
    """Still running or still waiting for someone: not history yet, so not deletable."""


# How many entries a history holds in all, sent with each page of it: Admin shows the real number.
TOTAL_HEADER = "X-Total-Count"


def not_hidden(kind: str, id_column):
    """The filter every Admin list of this kind applies."""
    hidden = select(HiddenHistoryEntry.item_id).where(HiddenHistoryEntry.kind == kind)
    return cast(id_column, String).not_in(hidden)


def hide(db: Session, kind: str, ids: Iterable[int | str]) -> int:
    """Marks these entries as deleted; the caller commits. Entries already hidden are skipped
    (a double tap, or both parents at once)."""
    wanted = {str(i) for i in ids}
    known = {
        row.item_id for row in db.query(HiddenHistoryEntry.item_id).filter(HiddenHistoryEntry.kind == kind)
    }
    new = wanted - known
    db.add_all(HiddenHistoryEntry(kind=kind, item_id=i) for i in new)
    return len(new)
