"""
Unit tests for the coin bonus service (app/services/bonuses.py).

Each test builds its own explicit children list via monkeypatch rather than
relying on the real .env, same pattern as tests/unit/test_coins.py.

To run just this file:
    pytest tests/unit/test_bonuses.py -v
"""
import pydantic
import pytest


def _children(monkeypatch):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "child1", "", "#000000", "c.json", "t.json", coin_pool=False),
        ChildConfig("child2", "child2", "", "#000000", "c.json", "t.json", coin_pool=False),
    ])


class TestCreateBonus:
    def test_creates_pending_bonus(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import create_bonus

        bonus = create_bonus(db, "child1", amount=5, time_band="19:00")

        assert bonus.child_id == "child1"
        assert bonus.amount == 5
        assert bonus.time_band == "19:00"
        assert bonus.claimed_at is None
        assert bonus.revoked_at is None

    def test_unknown_child_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import create_bonus
        from app.services.tasks import UnknownChildError

        with pytest.raises(UnknownChildError):
            create_bonus(db, "ghost", amount=5, time_band="19:00")

    def test_non_positive_amount_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import create_bonus

        with pytest.raises(ValueError):
            create_bonus(db, "child1", amount=0, time_band="19:00")


class TestClaimBonus:
    def test_claim_awards_coins(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import claim_bonus, create_bonus

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00")
        coins_awarded, balance, coins_gained_today, coins_lost_today = claim_bonus(db, "child1", bonus.id)

        assert coins_awarded == 5
        assert balance == 5
        assert coins_gained_today == 5
        assert coins_lost_today == 0

    def test_double_claim_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import BonusUnavailableError, claim_bonus, create_bonus

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00")
        claim_bonus(db, "child1", bonus.id)

        with pytest.raises(BonusUnavailableError):
            claim_bonus(db, "child1", bonus.id)

    def test_wrong_child_cannot_claim(self, db, monkeypatch):
        """ADR-0008-style ownership check — a bonus can only be claimed by its own child."""
        _children(monkeypatch)
        from app.services.bonuses import BonusNotOwnedError, claim_bonus, create_bonus

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00")

        with pytest.raises(BonusNotOwnedError):
            claim_bonus(db, "child2", bonus.id)

    def test_revoked_bonus_cannot_be_claimed(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import (
            BonusUnavailableError,
            claim_bonus,
            create_bonus,
            revoke_bonus,
        )

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00")
        revoke_bonus(db, bonus.id)

        with pytest.raises(BonusUnavailableError):
            claim_bonus(db, "child1", bonus.id)


class TestRevokeBonus:
    def test_revoke_pending_bonus_awards_nothing(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import create_bonus, revoke_bonus
        from app.services.coins import get_balance

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00")
        revoke_bonus(db, bonus.id)

        assert get_balance(db, "child1") == 0

    def test_revoke_claimed_bonus_reverses_the_coins(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import claim_bonus, create_bonus, revoke_bonus
        from app.services.coins import get_balance

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00")
        claim_bonus(db, "child1", bonus.id)
        assert get_balance(db, "child1") == 5

        revoke_bonus(db, bonus.id)

        assert get_balance(db, "child1") == 0

    def test_double_revoke_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import BonusAlreadyRevokedError, create_bonus, revoke_bonus

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00")
        revoke_bonus(db, bonus.id)

        with pytest.raises(BonusAlreadyRevokedError):
            revoke_bonus(db, bonus.id)


class TestListBonusesForChild:
    def test_includes_pending_claimed_and_revoked(self, db, monkeypatch):
        """Revoked bonuses stay visible to the child (styled as cancelled), not hidden."""
        _children(monkeypatch)
        from app.services.bonuses import (
            claim_bonus,
            create_bonus,
            list_bonuses_for_child,
            revoke_bonus,
        )

        pending = create_bonus(db, "child1", amount=1, time_band="08:00")
        claimed = create_bonus(db, "child1", amount=2, time_band="19:00")
        claim_bonus(db, "child1", claimed.id)
        revoked = create_bonus(db, "child1", amount=3, time_band="14:00")
        revoke_bonus(db, revoked.id)

        ids = {b.id for b in list_bonuses_for_child(db, "child1")}

        assert ids == {pending.id, claimed.id, revoked.id}

    def test_does_not_include_other_childs_bonuses(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import create_bonus, list_bonuses_for_child

        create_bonus(db, "child2", amount=1, time_band="08:00")

        assert list_bonuses_for_child(db, "child1") == []

    def test_does_not_include_yesterdays_bonus(self, db, monkeypatch):
        """A bonus granted (and possibly revoked) on a previous day shouldn't linger
        on the kiosk screen forever — same day-scoping as task occurrences."""
        _children(monkeypatch)
        from datetime import timedelta

        from app.services.bonuses import create_bonus, list_bonuses_for_child, revoke_bonus
        from app.services.coins import start_of_today_utc_naive

        old = create_bonus(db, "child1", amount=1, time_band="08:00")
        revoke_bonus(db, old.id)
        old.created_at = start_of_today_utc_naive() - timedelta(minutes=1)
        db.add(old)
        db.commit()

        today = create_bonus(db, "child1", amount=2, time_band="09:00")

        ids = {b.id for b in list_bonuses_for_child(db, "child1")}

        assert ids == {today.id}


class TestBonusMessage:
    def test_optional_message_is_stored(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import create_bonus

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00", message="for being extra helpful")

        assert bonus.message == "for being extra helpful"

    def test_message_defaults_to_none(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.bonuses import create_bonus

        bonus = create_bonus(db, "child1", amount=5, time_band="08:00")

        assert bonus.message is None


class TestCreateBonusRequestTimeBand:
    """CreateBonusRequest is the actual validation boundary (ADR-0016) — the
    service layer above treats time_band as an opaque string with no checks."""

    def test_accepts_valid_hourly_time(self):
        from app.schemas import CreateBonusRequest

        request = CreateBonusRequest(amount=5, time_band="14:00")

        assert request.time_band == "14:00"

    def test_rejects_time_outside_06_to_22(self):
        from app.schemas import CreateBonusRequest

        with pytest.raises(pydantic.ValidationError):
            CreateBonusRequest(amount=5, time_band="05:00")

    def test_rejects_non_hourly_time(self):
        from app.schemas import CreateBonusRequest

        with pytest.raises(pydantic.ValidationError):
            CreateBonusRequest(amount=5, time_band="14:30")

    def test_rejects_old_band_word(self):
        from app.schemas import CreateBonusRequest

        with pytest.raises(pydantic.ValidationError):
            CreateBonusRequest(amount=5, time_band="matin")
