"""The household's reward-unit icon choice (coin/star/heart, ADR-0036) —
purely cosmetic settings, same singleton-row shape as GradeSettings.
"""
import pytest

from app.services.reward_unit import (
    DEFAULT_UNIT,
    InvalidRewardUnitError,
    get_reward_unit,
    update_reward_unit,
)


class TestGetRewardUnit:
    def test_defaults_to_coin_when_no_row_exists(self, db):
        assert get_reward_unit(db) == DEFAULT_UNIT == "coin"

    def test_returns_the_saved_unit(self, db):
        update_reward_unit(db, "star")
        assert get_reward_unit(db) == "star"


class TestUpdateRewardUnit:
    def test_creates_the_row_when_none_exists(self, db):
        assert update_reward_unit(db, "heart") == "heart"
        assert get_reward_unit(db) == "heart"

    def test_updates_the_existing_row(self, db):
        update_reward_unit(db, "star")
        update_reward_unit(db, "heart")
        assert get_reward_unit(db) == "heart"

    def test_rejects_an_unsupported_unit(self, db):
        with pytest.raises(InvalidRewardUnitError):
            update_reward_unit(db, "diamond")
        # Rejecting an update must not leave a half-written row behind.
        assert get_reward_unit(db) == DEFAULT_UNIT

    def test_accepts_poop(self, db):
        assert update_reward_unit(db, "poop") == "poop"
        assert get_reward_unit(db) == "poop"

    @pytest.mark.parametrize("emoji", ["🦄", "🍕", "👨‍👩‍👧", "🇫🇷", "👍🏽", "  🦄 "])
    def test_accepts_a_custom_emoji(self, db, emoji):
        assert update_reward_unit(db, emoji) == emoji.strip()
        assert get_reward_unit(db) == emoji.strip()

    @pytest.mark.parametrize("bad", ["", "   ", "abc", "🦄a", "🦄 🦄", "🦄" * 17, "<b>"])
    def test_rejects_an_invalid_custom_unit(self, db, bad):
        with pytest.raises(InvalidRewardUnitError):
            update_reward_unit(db, bad)
