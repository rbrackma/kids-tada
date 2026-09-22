"""The household's chosen reward-unit icon — coin, star, heart, poop, or a
custom emoji the parent types in Admin.

Purely cosmetic: it only changes which glyph the kiosk and Admin render next
to a coin balance/cost, never the underlying ledger or coin math. A single
household-wide row, same singleton pattern as GradeSettings
(app/services/grades.py).
"""
import unicodedata

from sqlalchemy.orm import Session

from app.models import RewardUnitSettings

_SETTINGS_ID = "global"
DEFAULT_UNIT = "coin"
UNITS = ("coin", "star", "heart", "poop")
# Long enough for multi-code-point emoji (ZWJ families, flags, skin tones).
CUSTOM_MAX_LENGTH = 16


class InvalidRewardUnitError(Exception):
    """Neither a preset unit nor a valid custom emoji."""


def _is_custom_emoji(unit: str) -> bool:
    """A custom unit is stored as the emoji itself. Any ASCII character is
    rejected, which keeps typos of preset keys ("diamond") and plain text out;
    so are spaces and control characters.
    """
    if not 0 < len(unit) <= CUSTOM_MAX_LENGTH:
        return False
    return all(
        not ch.isascii() and unicodedata.category(ch)[0] != "Z"
        and unicodedata.category(ch) != "Cc"
        for ch in unit
    )


def get_reward_unit(db: Session) -> str:
    row = db.get(RewardUnitSettings, _SETTINGS_ID)
    return row.unit if row is not None else DEFAULT_UNIT


def update_reward_unit(db: Session, unit: str) -> str:
    unit = unit.strip()
    if unit not in UNITS and not _is_custom_emoji(unit):
        raise InvalidRewardUnitError(unit)

    row = db.get(RewardUnitSettings, _SETTINGS_ID)
    if row is None:
        row = RewardUnitSettings(id=_SETTINGS_ID, unit=unit)
        db.add(row)
    else:
        row.unit = unit
    db.commit()
    return row.unit
