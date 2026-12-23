"""How long a task stays « are you sure? » on the kiosk before the child can confirm it (ADR-0010).

Off until a parent switches it on. The number stays when it is off, so that switching it on again
brings back the household's own choice.
"""
from sqlalchemy.orm import Session

from app.models import ConfirmDelaySettings

_SETTINGS_ID = "global"
DEFAULT_SECONDS = 30
MIN_SECONDS, MAX_SECONDS = 3, 300


def get_confirm_delay(db: Session) -> tuple[bool, int]:
    row = db.get(ConfirmDelaySettings, _SETTINGS_ID)
    return (row.enabled, row.seconds) if row is not None else (False, DEFAULT_SECONDS)


def set_confirm_delay(db: Session, enabled: bool, seconds: int) -> None:
    row = db.get(ConfirmDelaySettings, _SETTINGS_ID)
    if row is None:
        row = ConfirmDelaySettings(id=_SETTINGS_ID)
        db.add(row)
    row.enabled, row.seconds = enabled, seconds
    db.commit()
