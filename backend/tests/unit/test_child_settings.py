"""
Unit tests for per-child setting overrides (app/services/child_settings.py).

To run just this file:
    pytest tests/unit/test_child_settings.py -v
"""
from app.core.config import ChildConfig
from app.services.child_settings import (
    clear_giphy_keywords_override,
    effective_giphy_keywords,
    get_giphy_keywords_override,
    set_giphy_keywords_override,
)


def _child(giphy_keywords: list[str]) -> ChildConfig:
    return ChildConfig("child1", "child1", "", "#000000", "c.json", "t.json", giphy_keywords=giphy_keywords)


class TestGetGiphyKeywordsOverride:
    def test_no_row_returns_none(self, db):
        assert get_giphy_keywords_override(db, "child1") is None

    def test_existing_row_returns_split_keywords(self, db):
        set_giphy_keywords_override(db, "child1", ["dinosaurs", "space"])
        assert get_giphy_keywords_override(db, "child1") == ["dinosaurs", "space"]


class TestSetGiphyKeywordsOverride:
    def test_creates_row_when_none_exists(self, db):
        result = set_giphy_keywords_override(db, "child1", ["dinosaurs"])
        assert result == ["dinosaurs"]
        assert get_giphy_keywords_override(db, "child1") == ["dinosaurs"]

    def test_updates_existing_row(self, db):
        set_giphy_keywords_override(db, "child1", ["dinosaurs"])
        set_giphy_keywords_override(db, "child1", ["space", "robots"])
        assert get_giphy_keywords_override(db, "child1") == ["space", "robots"]

    def test_strips_and_drops_blank_entries(self, db):
        result = set_giphy_keywords_override(db, "child1", ["  dinosaurs ", "", "  ", "space"])
        assert result == ["dinosaurs", "space"]

    def test_empty_list_is_an_explicit_override_not_a_missing_row(self, db):
        set_giphy_keywords_override(db, "child1", [])
        assert get_giphy_keywords_override(db, "child1") == []


class TestClearGiphyKeywordsOverride:
    def test_removes_the_row(self, db):
        set_giphy_keywords_override(db, "child1", ["dinosaurs"])
        clear_giphy_keywords_override(db, "child1")
        assert get_giphy_keywords_override(db, "child1") is None

    def test_no_row_is_a_no_op(self, db):
        clear_giphy_keywords_override(db, "child1")  # must not raise
        assert get_giphy_keywords_override(db, "child1") is None


class TestEffectiveGiphyKeywords:
    def test_falls_back_to_env_default_without_override(self, db):
        child = _child(["ferrari", "lamborghini"])
        assert effective_giphy_keywords(db, child) == ["ferrari", "lamborghini"]

    def test_db_override_takes_precedence(self, db):
        child = _child(["ferrari", "lamborghini"])
        set_giphy_keywords_override(db, "child1", ["dinosaurs"])
        assert effective_giphy_keywords(db, child) == ["dinosaurs"]

    def test_explicit_empty_override_beats_non_empty_env_default(self, db):
        child = _child(["ferrari", "lamborghini"])
        set_giphy_keywords_override(db, "child1", [])
        assert effective_giphy_keywords(db, child) == []
