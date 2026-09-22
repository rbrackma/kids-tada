"""The household's chosen reward-unit icon — coin, star, heart, or poop.

Purely cosmetic: it only changes which glyph the kiosk and Admin render next
to a coin balance/cost, never the underlying ledger or coin math. A single
household-wide row, same singleton pattern as GradeSettings
(app/services/grades.py).
"""
from sqlalchemy.orm import Session

from app.models import RewardUnitSettings

_SETTINGS_ID = "global"
DEFAULT_UNIT = "coin"
UNITS = ("coin", "star", "heart", "poop")


class InvalidRewardUnitError(Exception):
    """Not one of the supported units."""


def get_reward_unit(db: Session) -> str:
    row = db.get(RewardUnitSettings, _SETTINGS_ID)
    return row.unit if row is not None else DEFAULT_UNIT


def update_reward_unit(db: Session, unit: str) -> str:
    if unit not in UNITS:
        raise InvalidRewardUnitError(unit)

    row = db.get(RewardUnitSettings, _SETTINGS_ID)
    if row is None:
        row = RewardUnitSettings(id=_SETTINGS_ID, unit=unit)
        db.add(row)
    else:
        row.unit = unit
    db.commit()
    return row.unit
