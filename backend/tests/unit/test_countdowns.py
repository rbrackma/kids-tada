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
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "child1", "", "#000000", "t.json", coin_pool=pool),
        ChildConfig("child2", "child2", "", "#000000", "t.json", coin_pool=pool),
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

    def test_a_second_countdown_for_the_same_child_does_not_replace_the_first(self, db, monkeypatch):
        """ADR-0047: several flows run side by side — none supersedes another."""
        _children(monkeypatch)
        from app.services.countdowns import list_active_countdowns_for_child, start_countdown

        first = start_countdown(db, child_id="child1", pool=False, label="a", duration_seconds=60, penalty_coins=1)
        second = start_countdown(db, child_id="child1", pool=False, label="b", duration_seconds=60, penalty_coins=1)

        db.refresh(first)
        assert first.superseded_at is None
        assert [c.id for c in list_active_countdowns_for_child(db, "child1")] == [first.id, second.id]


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
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [
            ChildConfig("child1", "child1", "", "#000000", "t.json", coin_pool=True),
            ChildConfig("child2", "child2", "", "#000000", "t.json", coin_pool=False),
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
        from app.services.countdowns import (
            cancel_countdown,
            get_active_countdown_for_child,
            start_countdown,
        )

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
        from app.services.countdowns import (
            CountdownNotOwnedError,
            acknowledge_countdown,
            start_countdown,
        )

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
        from app.services.countdowns import (
            CountdownAlreadyResolvedError,
            cancel_countdown,
            start_countdown,
        )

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


# ─── Superhero flows (ADR-0047) ──────────────────────────────────────────────


def _age(db, countdown, seconds):
    from app.services.countdowns import _now_naive_utc
    countdown.started_at = _now_naive_utc() - timedelta(seconds=seconds)
    db.add(countdown)
    db.commit()


class TestSuperStop:
    def _start(self, db):
        from app.services.countdowns import start_countdown
        return start_countdown(
            db, child_id="child1", pool=False, label="La tablette", duration_seconds=60,
            penalty_coins=3, mode="stop", source="kiosk",
        )

    def test_cannot_be_answered_while_running(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import (
            CountdownStillRunningError,
            acknowledge_countdown,
            admit_not_stopped,
        )

        countdown = self._start(db)
        with pytest.raises(CountdownStillRunningError):
            acknowledge_countdown(db, "child1", countdown.id)
        with pytest.raises(CountdownStillRunningError):
            admit_not_stopped(db, "child1", countdown.id)

    def test_yes_after_time_is_up_costs_nothing(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import acknowledge_countdown

        countdown = self._start(db)
        _age(db, countdown, 61)
        acknowledge_countdown(db, "child1", countdown.id)

        assert get_balance(db, "child1") == 0

    def test_no_after_time_is_up_costs_the_normal_penalty(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import admit_not_stopped

        countdown = self._start(db)
        _age(db, countdown, 61)
        admit_not_stopped(db, "child1", countdown.id)

        assert get_balance(db, "child1") == -3
        assert countdown.penalty_source == "admitted"

    def test_caught_cheating_costs_double(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import acknowledge_countdown, enforce_penalty

        countdown = self._start(db)
        _age(db, countdown, 61)
        acknowledge_countdown(db, "child1", countdown.id)
        enforce_penalty(db, countdown.id, cheat=True)

        assert get_balance(db, "child1") == -6
        assert countdown.applied_penalty_coins == 6

    def test_gets_a_longer_answer_window_before_timing_out(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import (
            GRACE_SECONDS,
            STOP_ANSWER_SECONDS,
            sweep_expired_countdowns,
        )

        countdown = self._start(db)
        _age(db, countdown, 60 + GRACE_SECONDS + 1)
        assert sweep_expired_countdowns(db) == []

        _age(db, countdown, 60 + STOP_ANSWER_SECONDS + 1)
        assert [c.id for c in sweep_expired_countdowns(db)] == [countdown.id]


class TestSuperListen:
    def _start(self, db, extras=None):
        from app.services.countdowns import start_countdown
        return start_countdown(
            db, child_id="child1", pool=False, label="", duration_seconds=60, penalty_coins=2,
            mode="listen", source="kiosk",
            listen_tasks=[{"child_id": "child1", "task_id": "t1_2026-11-11", "summary": "Brosser les dents", "list_label": "Le matin"}],
            extra_tasks=extras or [],
        )

    def _complete(self, db):
        from datetime import date

        from app.models import TaskOccurrence
        db.add(TaskOccurrence(
            id="t1_2026-11-11", child_id="child1", google_task_id="t1",
            occurrence_date=date(2026, 11, 11), title="Brosser les dents",
        ))
        db.commit()

    def test_keeps_the_name_of_each_tasks_list(self, db, monkeypatch):
        _children(monkeypatch)
        import json

        from app.schemas import ListenTaskOut
        from app.services.countdowns import listen_task_status
        countdown = self._start(db)
        assert [t["list_label"] for t in listen_task_status(db, countdown)] == ["Le matin"]
        countdown.listen_tasks = json.dumps([{"child_id": "child1", "task_id": "t1", "summary": "Lire"}])  # from before
        assert [ListenTaskOut(**t).list_label for t in listen_task_status(db, countdown)] == [""]

    def test_needs_at_least_one_task(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown

        with pytest.raises(ValueError):
            start_countdown(db, child_id="child1", pool=False, label="", duration_seconds=60,
                            penalty_coins=2, mode="listen")

    def test_builds_a_label_from_its_tasks(self, db, monkeypatch):
        _children(monkeypatch)
        countdown = self._start(db, extras=["Ranger le salon"])
        assert "Brosser les dents" in countdown.label
        assert "Ranger le salon" in countdown.label

    def test_cannot_be_acknowledged_before_every_task_is_ticked(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import CountdownTasksIncompleteError, acknowledge_countdown

        countdown = self._start(db)
        with pytest.raises(CountdownTasksIncompleteError):
            acknowledge_countdown(db, "child1", countdown.id)

    def test_succeeds_on_its_own_once_every_task_is_ticked(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import sweep_expired_countdowns, tick_extra_task

        countdown = self._start(db, extras=["Ranger le salon"])
        self._complete(db)
        sweep_expired_countdowns(db)
        db.refresh(countdown)
        assert countdown.acknowledged_at is None  # free-text task still open

        tick_extra_task(db, "child1", countdown.id, 0)
        db.refresh(countdown)
        assert countdown.acknowledged_at is not None
        assert get_balance(db, "child1") == 0

    def test_penalized_at_the_deadline_when_tasks_are_left(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.countdowns import GRACE_SECONDS, sweep_expired_countdowns

        countdown = self._start(db)
        _age(db, countdown, 60 + GRACE_SECONDS + 1)
        sweep_expired_countdowns(db)

        assert get_balance(db, "child1") == -2


class TestUpdateCountdown:
    def test_parent_can_adjust_a_running_countdown(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import start_countdown, update_countdown

        countdown = start_countdown(db, child_id="child1", pool=False, label="x", duration_seconds=60,
                                    penalty_coins=3, mode="stop", source="kiosk")
        update_countdown(db, countdown.id, penalty_coins=1, duration_seconds=300, label="y")

        assert (countdown.penalty_coins, countdown.duration_seconds, countdown.label) == (1, 300, "y")


class TestSuperStopOptions:
    def test_add_list_delete(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.countdowns import (
            create_super_stop_option,
            delete_super_stop_option,
            list_super_stop_options,
        )

        option = create_super_stop_option(db, "child1", "  La tablette ")
        create_super_stop_option(db, "child2", "La télé")

        assert [o.label for o in list_super_stop_options(db, "child1")] == ["La tablette"]
        delete_super_stop_option(db, option.id)
        assert list_super_stop_options(db, "child1") == []
