"""The sign-in of a module that is no longer used (ADR-0089).

Switching a module off stops it, but its saved sign-in stays on the NAS, and the module's own
« Déconnecter » is out of reach once its container is gone. What the backend can always reach is the
key that opens the sign-in, in `secrets/<module>/` (ADR-0071, ADR-0076): without it, what is left on the
module's volume can never be read again. So a key still there means a sign-in may be too, and erasing
the sign-in is deleting its key.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import KeptSignIn
from app.services import household
from app.services.modules import REGISTRY
from app.services.pause import pause

logger = logging.getLogger("uvicorn.error")

# Container -> its key, as each module's own code names it.
KEYS = {
    "kids-tada-school-pronote": "pronote/database.key",
    "kids-tada-school-schulmanager": "schulmanager/database.key",
    "kids-tada-familylink": "familylink/signin.key",
    "kids-tada-steam": "steam/signin.key",
    "kids-tada-familysafety": "familysafety/signin.key",
}


class NotALeftover(Exception):
    """The module is in use, or has no saved sign-in: nothing may be erased."""


@dataclass
class Leftover:
    container: str
    kept: bool  # a parent chose to keep it: no longer asked, still erasable


def _key(container: str) -> Path:
    return Path(settings.secrets_dir) / KEYS[container]


def find(db: Session) -> list[Leftover]:
    if household.profiles() is None:  # local development: nothing says what is switched on
        return []
    kept = {row.container: row for row in db.query(KeptSignIn)}
    found = []
    for spec in REGISTRY:
        if spec.container not in KEYS:
            continue
        if spec.enabled() is False and _key(spec.container).is_file():
            found.append(Leftover(spec.container, kept=spec.container in kept))
        elif spec.container in kept:  # used again, or erased: the next time it is switched off, ask again
            db.delete(kept[spec.container])
    db.commit()
    return found


def _require(db: Session, container: str) -> None:
    if container not in {left.container for left in find(db)}:
        raise NotALeftover(container)


def keep(db: Session, container: str) -> None:
    _require(db, container)
    db.merge(KeptSignIn(container=container, kept_at=datetime.now(UTC)))
    db.commit()


def erase(db: Session, container: str) -> None:
    _require(db, container)
    _key(container).unlink(missing_ok=True)
    logger.info("Erased the key to the saved sign-in of %s, which is switched off", container)
    db.query(KeptSignIn).filter_by(container=container).delete()
    db.commit()
    pause.forget()


def kiosk_problems(db: Session) -> list[dict]:
    """For the kiosk's ⚙️: that there is something to decide in Admin. Nothing is erased from there."""
    return [
        {"container": left.container, "docs": "docs/how-to/add-modules.md#remove-one", "code": "sign_in_left"}
        for left in find(db) if not left.kept
    ]
