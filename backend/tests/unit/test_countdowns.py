"""
Unit tests for the countdown pressure-timer service (app/services/countdowns.py).

Same monkeypatched-children pattern as tests/unit/test_bonuses.py.

To run just this file:
    pytest tests/unit/test_countdowns.py -v
"""
from datetime import timedelta

import pytest


def _children(monkeypatch, *, pool=False):
    from app.core.config import ChildConfig, settings
    monkeypatch.setattr(settings, "_children", [
        ChildConfig("child1", "child1", "", "#000000", "c.json", "t.json", coin_pool=pool),
        ChildConfig("child2", "child2", "", "#000000", "c.json", "t.json", coin_pool=pool),
    ])


class TestStartCountdown:
    def test_creates_pending_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown

        countdown = start_countdown(
            db, child_id="child1", pool=False, label="Arrête la tablette",
            duration_seconds=300, penalty_coins=2,
        )

        assert countdown.child_id == "child1"
        assert countdown.pool is False
        assert countdown.duration_seconds == 300
        assert countdown.penalty_coins == 2
        assert countdown.acknowledged_at is None
        assert countdown.penalty_applied_at is None
        assert countdown.cancelled_at is None
        assert countdown.superseded_at is None

    def test_unknown_child_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown
        from app.services.tasks import UnknownChildError

        with pytest.raises(UnknownChildError):
            start_countdown(db, child_id="ghost", pool=False, label="x", duration_seconds=60, penalty_coins=1)

    def test_empty_label_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown

        with pytest.raises(ValueError):
            start_countdown(db, child_id="child1", pool=False, label="   ", duration_seconds=60, penalty_coins=1)

    def test_non_positive_duration_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown

        with pytest.raises(ValueError):
            start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=0, penalty_coins=1)

    def test_non_positive_penalty_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown

        with pytest.raises(ValueError):
            start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=0)

    def test_pool_with_no_pooled_children_raises(self, db, monkeypatch):
        _children(monkeypatch, pool=False)
        from app.services.countdowns import NoPooledChildrenError, start_countdown

        with pytest.raises(NoPooledChildrenError):
            start_countdown(db, child_id=None, pool=True, label="x", duration_seconds=60, penalty_coins=1)

    def test_pool_countdown_has_no_child_id(self, db, monkeypatch):
        _children(monkeypatch, pool=True)
        from app.services.countdowns import start_countdown

        countdown = start_countdown(db, child_id=None, pool=True, label="x", duration_seconds=60, penalty_coins=1)

        assert countdown.pool is True
        assert countdown.child_id is None

    def test_starting_a_new_one_supersedes_the_previous_active_one(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown

        first = start_countdown(db, child_id="child1", pool=False, label="a", duration_seconds=60, penalty_coins=1)
        second = start_countdown(db, child_id="child1", pool=False, label="b", duration_seconds=60, penalty_coins=1)

        db.refresh(first)
        assert first.superseded_at is not None
        assert second.superseded_at is None

    def test_does_not_supersede_a_different_childs_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown

        other = start_countdown(db, child_id="child2", pool=False, label="a", duration_seconds=60, penalty_coins=1)
        start_countdown(db, child_id="child1", pool=False, label="b", duration_seconds=60, penalty_coins=1)

        db.refresh(other)
        assert other.superseded_at is None


class TestGetActiveCountdownForChild:
    def test_returns_none_when_no_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import get_active_countdown_for_child

        assert get_active_countdown_for_child(db, "child1") is None

    def test_returns_the_unresolved_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import get_active_countdown_for_child, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)

        active = get_active_countdown_for_child(db, "child1")
        assert active is not None
        assert active.id == countdown.id

    def test_does_not_return_another_childs_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import get_active_countdown_for_child, start_countdown

        start_countdown(db, child_id="child2", pool=False, label="x", duration_seconds=60, penalty_coins=1)

        assert get_active_countdown_for_child(db, "child1") is None

    def test_pool_countdown_visible_to_every_pooled_child(self, db, monkeypatch):
        _children(monkeypatch, pool=True)
        from app.services.countdowns import get_active_countdown_for_child, start_countdown

        countdown = start_countdown(db, child_id=None, pool=True, label="x", duration_seconds=60, penalty_coins=1)

        assert get_active_countdown_for_child(db, "child1").id == countdown.id
        assert get_active_countdown_for_child(db, "child2").id == countdown.id

    def test_pool_countdown_not_visible_to_a_non_pooled_child(self, db, monkeypatch):
        from app.core.config import ChildConfig, settings
        monkeypatch.setattr(settings, "_children", [
            ChildConfig("child1", "child1", "", "#000000", "c.json", "t.json", coin_pool=True),
            ChildConfig("child2", "child2", "", "#000000", "c.json", "t.json", coin_pool=False),
        ])
        from app.services.countdowns import get_active_countdown_for_child, start_countdown

        start_countdown(db, child_id=None, pool=True, label="x", duration_seconds=60, penalty_coins=1)

        assert get_active_countdown_for_child(db, "child2") is None

    def test_disappears_once_the_result_display_window_has_passed(self, db, monkeypatch):
        """Right after being acknowledged the outcome should still show briefly,
        but not forever — this is what lets the kiosk return to its normal view."""
        _children(monkeypatch)
        from app.services.countdowns import (
            RESULT_DISPLAY_SECONDS,
            _now_naive_utc,
            acknowledge_countdown,
            get_active_countdown_for_child,
            start_countdown,
        )

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
        acknowledge_countdown(db, "child1", countdown.id)

        assert get_active_countdown_for_child(db, "child1") is not None

        countdown.acknowledged_at = _now_naive_utc() - timedelta(seconds=RESULT_DISPLAY_SECONDS + 1)
        db.add(countdown)
        db.commit()

        assert get_active_countdown_for_child(db, "child1") is None

    def test_cancelled_countdown_never_reappears(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import cancel_countdown, get_active_countdown_for_child, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
        cancel_countdown(db, countdown.id)

        assert get_active_countdown_for_child(db, "child1") is None

    def test_an_older_unresolved_countdown_of_a_different_scope_still_shows(self, db, monkeypatch):
        """Regression: picking only the single most-recently-*started* row (across
        both this child's individual countdowns and any pool-wide ones) could hide
        an older, still-live countdown of the other scope the moment a newer one
        of the other scope resolved and aged out of its display window — the
        child would then get no visible warning at all before it auto-penalizes."""
        _children(monkeypatch, pool=True)
        from app.services.countdowns import (
            RESULT_DISPLAY_SECONDS,
            _now_naive_utc,
            acknowledge_countdown,
            get_active_countdown_for_child,
            start_countdown,
        )

        individual = start_countdown(
            db, child_id="child1", pool=False, label="individual", duration_seconds=600, penalty_coins=1
        )
        pool_countdown = start_countdown(
            db, child_id=None, pool=True, label="pool", duration_seconds=60, penalty_coins=1
        )
        acknowledge_countdown(db, "child1", pool_countdown.id)
        pool_countdown.acknowledged_at = _now_naive_utc() - timedelta(seconds=RESULT_DISPLAY_SECONDS + 1)
        db.add(pool_countdown)
        db.commit()

        active = get_active_countdown_for_child(db, "child1")

        assert active is not None
        assert active.id == individual.id


class TestAcknowledgeCountdown:
    def test_marks_acknowledged(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import acknowledge_countdown, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
        result = acknowledge_countdown(db, "child1", countdown.id)

        assert result.acknowledged_at is not None

    def test_does_not_charge_coins(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import acknowledge_countdown, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=5)
        acknowledge_countdown(db, "child1", countdown.id)

        assert get_balance(db, "child1") == 0

    def test_wrong_child_cannot_acknowledge(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import CountdownNotOwnedError, acknowledge_countdown, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)

        with pytest.raises(CountdownNotOwnedError):
            acknowledge_countdown(db, "child2", countdown.id)

    def test_any_pooled_child_can_acknowledge_a_pool_countdown(self, db, monkeypatch):
        _children(monkeypatch, pool=True)
        from app.services.countdowns import acknowledge_countdown, start_countdown

        countdown = start_countdown(db, child_id=None, pool=True, label="x", duration_seconds=60, penalty_coins=1)

        result = acknowledge_countdown(db, "child2", countdown.id)
        assert result.acknowledged_at is not None

    def test_double_acknowledge_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import (
            CountdownAlreadyResolvedError,
            acknowledge_countdown,
            start_countdown,
        )

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
        acknowledge_countdown(db, "child1", countdown.id)

        with pytest.raises(CountdownAlreadyResolvedError):
            acknowledge_countdown(db, "child1", countdown.id)

    def test_unknown_countdown_raises_not_found(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import CountdownNotFoundError, acknowledge_countdown

        with pytest.raises(CountdownNotFoundError):
            acknowledge_countdown(db, "child1", 999)


class TestCancelCountdown:
    def test_cancels_pending_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import cancel_countdown, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
        result = cancel_countdown(db, countdown.id)

        assert result.cancelled_at is not None

    def test_cancel_after_acknowledge_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import (
            CountdownAlreadyResolvedError,
            acknowledge_countdown,
            cancel_countdown,
            start_countdown,
        )

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
        acknowledge_countdown(db, "child1", countdown.id)

        with pytest.raises(CountdownAlreadyResolvedError):
            cancel_countdown(db, countdown.id)

    def test_double_cancel_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import CountdownAlreadyResolvedError, cancel_countdown, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
        cancel_countdown(db, countdown.id)

        with pytest.raises(CountdownAlreadyResolvedError):
            cancel_countdown(db, countdown.id)


class TestEnforcePenalty:
    def test_applies_penalty_to_an_unacknowledged_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import enforce_penalty, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=3)
        result = enforce_penalty(db, countdown.id)

        assert result.penalty_applied_at is not None
        assert result.penalty_source == "enforced"
        assert get_balance(db, "child1") == -3

    def test_overrides_an_already_acknowledged_countdown(self, db, monkeypatch):
        """The core ask: a parent can still dock coins even though the child
        tapped 'acknowledge' in time — e.g. tapped in anger without complying."""
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import acknowledge_countdown, enforce_penalty, start_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=3)
        acknowledge_countdown(db, "child1", countdown.id)

        result = enforce_penalty(db, countdown.id)

        assert result.acknowledged_at is not None
        assert result.penalty_applied_at is not None
        assert get_balance(db, "child1") == -3

    def test_double_enforce_raises_and_does_not_double_charge(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import (
            CountdownAlreadyPenalizedError,
            enforce_penalty,
            start_countdown,
        )

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=3)
        enforce_penalty(db, countdown.id)

        with pytest.raises(CountdownAlreadyPenalizedError):
            enforce_penalty(db, countdown.id)
        assert get_balance(db, "child1") == -3

    def test_enforce_after_cancel_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import (
            CountdownAlreadyResolvedError,
            cancel_countdown,
            enforce_penalty,
            start_countdown,
        )

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=1)
        cancel_countdown(db, countdown.id)

        with pytest.raises(CountdownAlreadyResolvedError):
            enforce_penalty(db, countdown.id)

    def test_pool_countdown_penalty_hits_the_shared_balance(self, db, monkeypatch):
        _children(monkeypatch, pool=True)
        from app.services.coins import get_balance
        from app.services.countdowns import enforce_penalty, start_countdown

        countdown = start_countdown(db, child_id=None, pool=True, label="x", duration_seconds=60, penalty_coins=4)
        enforce_penalty(db, countdown.id)

        assert get_balance(db, "child1") == -4
        assert get_balance(db, "child2") == -4

    def test_unknown_countdown_raises_not_found(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import CountdownNotFoundError, enforce_penalty

        with pytest.raises(CountdownNotFoundError):
            enforce_penalty(db, 999)


class TestSweepExpiredCountdowns:
    def test_does_nothing_before_expiry(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import start_countdown, sweep_expired_countdowns

        start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=300, penalty_coins=1)

        expired = sweep_expired_countdowns(db)

        assert expired == []
        assert get_balance(db, "child1") == 0

    def test_applies_penalty_once_duration_plus_grace_has_elapsed(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import (
            GRACE_SECONDS,
            _now_naive_utc,
            start_countdown,
            sweep_expired_countdowns,
        )

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=2)
        countdown.started_at = _now_naive_utc() - timedelta(seconds=60 + GRACE_SECONDS + 1)
        db.add(countdown)
        db.commit()

        expired = sweep_expired_countdowns(db)

        assert [c.id for c in expired] == [countdown.id]
        assert get_balance(db, "child1") == -2

    def test_does_not_penalize_an_acknowledged_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import (
            GRACE_SECONDS,
            _now_naive_utc,
            acknowledge_countdown,
            start_countdown,
            sweep_expired_countdowns,
        )

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=2)
        acknowledge_countdown(db, "child1", countdown.id)
        countdown.started_at = _now_naive_utc() - timedelta(seconds=60 + GRACE_SECONDS + 1)
        db.add(countdown)
        db.commit()

        expired = sweep_expired_countdowns(db)

        assert expired == []
        assert get_balance(db, "child1") == 0

    def test_running_the_sweep_twice_never_double_charges(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import (
            GRACE_SECONDS,
            _now_naive_utc,
            start_countdown,
            sweep_expired_countdowns,
        )

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60, penalty_coins=2)
        countdown.started_at = _now_naive_utc() - timedelta(seconds=60 + GRACE_SECONDS + 1)
        db.add(countdown)
        db.commit()

        sweep_expired_countdowns(db)
        second_pass = sweep_expired_countdowns(db)

        assert second_pass == []
        assert get_balance(db, "child1") == -2
