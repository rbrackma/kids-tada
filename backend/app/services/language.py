"""The household's interface language (ADR-0051): French, English, German or Dutch.

One household-wide choice, made in Admin and read by the kiosk and Admin from
GET /config. It only changes the interface text, never household data. A single
row, same singleton pattern as the reward unit (app/services/reward_unit.py).
"""
from sqlalchemy.orm import Session

from app.models import LanguageSettings

_SETTINGS_ID = "global"
DEFAULT_LANGUAGE = "fr"
LANGUAGES = ("fr", "en", "de", "nl")


class InvalidLanguageError(Exception):
    """Not one of LANGUAGES."""


def get_language(db: Session) -> str:
    row = db.get(LanguageSettings, _SETTINGS_ID)
    # A value no longer offered (hand-edited database) falls back to the default.
    return row.language if row is not None and row.language in LANGUAGES else DEFAULT_LANGUAGE


def update_language(db: Session, language: str) -> str:
    language = language.strip().lower()
    if language not in LANGUAGES:
        raise InvalidLanguageError(language)

    row = db.get(LanguageSettings, _SETTINGS_ID)
    if row is None:
        row = LanguageSettings(id=_SETTINGS_ID, language=language)
        db.add(row)
    else:
        row.language = language
    db.commit()
    return row.language
