"""The household interface language (ADR-0051) — singleton row, fr by default."""
import pytest

from app.models import LanguageSettings
from app.services.language import (
    DEFAULT_LANGUAGE,
    InvalidLanguageError,
    get_language,
    update_language,
)


def test_defaults_to_french_when_no_row_exists(db):
    assert get_language(db) == DEFAULT_LANGUAGE == "fr"


def test_saves_and_reads_back(db):
    assert update_language(db, "de") == "de"
    assert get_language(db) == "de"
    update_language(db, " EN ")
    assert get_language(db) == "en"
    assert db.query(LanguageSettings).count() == 1


def test_rejects_an_unsupported_language(db):
    with pytest.raises(InvalidLanguageError):
        update_language(db, "es")
    assert get_language(db) == "fr"


def test_a_stored_value_no_longer_offered_reads_as_the_default(db):
    db.add(LanguageSettings(id="global", language="xx"))
    db.commit()
    assert get_language(db) == "fr"
