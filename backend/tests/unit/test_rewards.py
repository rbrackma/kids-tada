"""
Unit tests for the reward catalog service (app/services/rewards.py).

Flow under test: a parent maintains an ordered list of rewards per child (or
the shared "common bucket") and directly redeems/undoes them — there is no
child-side request/approve step.

To run just this file:
    pytest tests/unit/test_rewards.py -v
"""
import pytest


def _children(monkeypatch, coin_pool=False):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "child1", "", "#000000", "c.json", "t.json", coin_pool=coin_pool),
        ChildConfig("child2", "child2", "", "#000000", "c.json", "t.json", coin_pool=coin_pool),
    ])


class TestCreateReward:
    def test_creates_reward_at_position_zero(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward

        reward = create_reward(db, "child1", title="Movie night", coin_cost=5)

        assert reward.child_id == "child1"
        assert reward.title == "Movie night"
        assert reward.coin_cost == 5
        assert reward.position == 0
        assert reward.redeemed_at is None

    def test_second_reward_gets_next_position(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward

        create_reward(db, "child1", title="Movie night", coin_cost=5)
        second = create_reward(db, "child1", title="Extra dessert", coin_cost=2)

        assert second.position == 1

    def test_positions_are_scoped_per_child(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward

        create_reward(db, "child1", title="Movie night", coin_cost=5)
        other_childs_first = create_reward(db, "child2", title="Sleepover", coin_cost=3)

        assert other_childs_first.position == 0

    def test_unknown_child_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward
        from app.services.tasks import UnknownChildError

        with pytest.raises(UnknownChildError):
            create_reward(db, "ghost", title="Movie night", coin_cost=5)

    def test_non_positive_cost_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward

        with pytest.raises(ValueError):
            create_reward(db, "child1", title="Movie night", coin_cost=0)

    def test_blank_title_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward

        with pytest.raises(ValueError):
            create_reward(db, "child1", title="   ", coin_cost=5)

    def test_common_bucket_requires_a_configured_pool(self, db, monkeypatch):
        _children(monkeypatch, coin_pool=False)
        from app.services.rewards import COMMON_BUCKET_ID, create_reward

        with pytest.raises(ValueError):
            create_reward(db, COMMON_BUCKET_ID, title="Family trip", coin_cost=50)

    def test_common_bucket_reward_created_when_pool_configured(self, db, monkeypatch):
        _children(monkeypatch, coin_pool=True)
        from app.services.rewards import COMMON_BUCKET_ID, create_reward

        reward = create_reward(db, COMMON_BUCKET_ID, title="Family trip", coin_cost=50)

        assert reward.child_id == COMMON_BUCKET_ID


class TestListRewards:
    def test_returns_in_position_order(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, list_rewards

        first = create_reward(db, "child1", title="A", coin_cost=1)
        second = create_reward(db, "child1", title="B", coin_cost=2)

        assert [r.id for r in list_rewards(db, "child1")] == [first.id, second.id]

    def test_does_not_include_other_owners_rewards(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, list_rewards

        create_reward(db, "child2", title="Sleepover", coin_cost=3)

        assert list_rewards(db, "child1") == []

    def test_redeemed_rewards_stay_in_the_list(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, list_rewards, redeem_reward

        reward = create_reward(db, "child1", title="A", coin_cost=1)
        redeem_reward(db, reward.id)

        ids = {r.id for r in list_rewards(db, "child1")}
        assert ids == {reward.id}


class TestUpdateReward:
    def test_updates_title_and_cost(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, update_reward

        reward = create_reward(db, "child1", title="A", coin_cost=1)
        updated = update_reward(db, reward.id, title="Renamed", coin_cost=9)

        assert updated.title == "Renamed"
        assert updated.coin_cost == 9

    def test_partial_update_leaves_other_field_untouched(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, update_reward

        reward = create_reward(db, "child1", title="A", coin_cost=1)
        updated = update_reward(db, reward.id, title=None, coin_cost=9)

        assert updated.title == "A"
        assert updated.coin_cost == 9

    def test_can_update_an_already_redeemed_reward(self, db, monkeypatch):
        """The catalog stays parent-editable regardless of redemption history."""
        _children(monkeypatch)
        from app.services.rewards import create_reward, redeem_reward, update_reward

        reward = create_reward(db, "child1", title="A", coin_cost=1)
        redeem_reward(db, reward.id)

        updated = update_reward(db, reward.id, title="Renamed", coin_cost=None)

        assert updated.title == "Renamed"

    def test_unknown_reward_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import RewardNotFoundError, update_reward

        with pytest.raises(RewardNotFoundError):
            update_reward(db, 999, title="X", coin_cost=None)


class TestDeleteReward:
    def test_deletes_unredeemed_reward(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, delete_reward, list_rewards

        reward = create_reward(db, "child1", title="A", coin_cost=1)
        delete_reward(db, reward.id)

        assert list_rewards(db, "child1") == []

    def test_deleting_a_used_reward_keeps_the_coins_spent_and_the_stats(self, db, monkeypatch):
        _children(monkeypatch)
        from app.models import RewardPurchase
        from app.services.coins import get_balance
        from app.services.rewards import create_reward, delete_reward, list_rewards, redeem_reward

        reward = create_reward(db, "child1", title="A", coin_cost=4)
        redeem_reward(db, reward.id)
        before = get_balance(db, "child1")
        delete_reward(db, reward.id)

        assert list_rewards(db, "child1") == []
        assert get_balance(db, "child1") == before
        assert db.query(RewardPurchase).one().title == "A"


class TestRewardHistory:
    def _used(self, db, title, days_ago, owner="child1"):
        """Created in the reverse order of use, on purpose: ids don't tell when."""
        from datetime import timedelta

        from app.services.coins import start_of_today_utc_naive
        from app.services.rewards import create_reward, redeem_reward

        reward = redeem_reward(db, create_reward(db, owner, title=title, coin_cost=2).id)
        if days_ago:
            reward.redeemed_at = start_of_today_utc_naive() - timedelta(days=days_ago)
            db.commit()
        return reward

    def test_only_what_was_used_before_today_is_history(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, list_reward_history, list_rewards

        create_reward(db, "child1", title="open", coin_cost=1)
        self._used(db, "today", 0)
        self._used(db, "old", 3)
        self._used(db, "other", 3, owner="child2")

        assert [r.title for r in list_rewards(db, "child1", "current")] == ["open", "today"]
        assert [r.title for r in list_reward_history(db, "child1")] == ["old"]

    def test_pages_last_used_first(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import list_reward_history

        for days in (1, 2, 3, 3, 5):
            self._used(db, f"-{days}", days)
        first = list_reward_history(db, "child1", limit=3)
        rest = list_reward_history(db, "child1", limit=3, before_id=first[-1].id)

        assert [r.title for r in first + rest] == ["-1", "-2", "-3", "-3", "-5"]
        assert len({r.id for r in first + rest}) == 5

    def test_delete_all_touches_only_that_history(self, db, monkeypatch):
        _children(monkeypatch)
        from app.models import RewardPurchase
        from app.services.coins import get_balance
        from app.services.rewards import (
            create_reward,
            delete_reward_history,
            list_reward_history,
            list_rewards,
        )

        create_reward(db, "child1", title="open", coin_cost=1)
        for days in (0, 1, 2):
            self._used(db, f"-{days}", days)
        self._used(db, "other", 2, owner="child2")
        before = get_balance(db, "child1")

        assert delete_reward_history(db, "child1") == 2
        assert list_reward_history(db, "child1") == []
        assert [r.title for r in list_rewards(db, "child1")] == ["open", "-0"]
        assert len(list_reward_history(db, "child2")) == 1
        assert get_balance(db, "child1") == before
        assert db.query(RewardPurchase).count() == 4


class TestMoveReward:
    def test_move_steps_over_used_rewards(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, list_rewards, move_reward, redeem_reward

        first = create_reward(db, "child1", title="A", coin_cost=1)
        used = create_reward(db, "child1", title="used", coin_cost=1)
        last = create_reward(db, "child1", title="B", coin_cost=2)
        redeem_reward(db, used.id)
        move_reward(db, last.id, "up")

        assert [r.id for r in list_rewards(db, "child1") if not r.redeemed_at] == [last.id, first.id]

    def test_move_down_swaps_with_next(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, move_reward

        first = create_reward(db, "child1", title="A", coin_cost=1)
        second = create_reward(db, "child1", title="B", coin_cost=2)

        rewards = move_reward(db, first.id, "down")

        assert [r.id for r in rewards] == [second.id, first.id]

    def test_move_up_swaps_with_previous(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, move_reward

        first = create_reward(db, "child1", title="A", coin_cost=1)
        second = create_reward(db, "child1", title="B", coin_cost=2)

        rewards = move_reward(db, second.id, "up")

        assert [r.id for r in rewards] == [second.id, first.id]

    def test_move_up_at_top_is_a_noop(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, move_reward

        first = create_reward(db, "child1", title="A", coin_cost=1)
        second = create_reward(db, "child1", title="B", coin_cost=2)

        rewards = move_reward(db, first.id, "up")

        assert [r.id for r in rewards] == [first.id, second.id]

    def test_move_down_at_bottom_is_a_noop(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, move_reward

        first = create_reward(db, "child1", title="A", coin_cost=1)
        second = create_reward(db, "child1", title="B", coin_cost=2)

        rewards = move_reward(db, second.id, "down")

        assert [r.id for r in rewards] == [first.id, second.id]


class TestRedeemReward:
    def test_redeem_debits_the_childs_balance(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import award_coin, get_balance
        from app.services.rewards import create_reward, redeem_reward

        award_coin(db, "child1", "occ-1", coin_value=10)
        reward = create_reward(db, "child1", title="A", coin_cost=4)

        redeem_reward(db, reward.id)

        assert get_balance(db, "child1") == 6

    def test_redeem_sets_redeemed_at(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, redeem_reward

        reward = create_reward(db, "child1", title="A", coin_cost=1)
        redeemed = redeem_reward(db, reward.id)

        assert redeemed.redeemed_at is not None

    def test_double_redeem_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import RewardAlreadyRedeemedError, create_reward, redeem_reward

        reward = create_reward(db, "child1", title="A", coin_cost=1)
        redeem_reward(db, reward.id)

        with pytest.raises(RewardAlreadyRedeemedError):
            redeem_reward(db, reward.id)

    def test_redeem_allowed_even_without_enough_coins(self, db, monkeypatch):
        """A parent can override in person — the balance can go negative;
        nothing here second-guesses that call."""
        _children(monkeypatch)
        from app.services.coins import get_balance
        from app.services.rewards import create_reward, redeem_reward

        reward = create_reward(db, "child1", title="Expensive", coin_cost=100)
        redeem_reward(db, reward.id)

        assert get_balance(db, "child1") == -100

    def test_redeem_common_bucket_debits_the_shared_pool(self, db, monkeypatch):
        _children(monkeypatch, coin_pool=True)
        from app.services.coins import award_coin, get_balance, get_common_balance
        from app.services.rewards import COMMON_BUCKET_ID, create_reward, redeem_reward

        award_coin(db, "child1", "occ-1", coin_value=10)
        reward = create_reward(db, COMMON_BUCKET_ID, title="Family trip", coin_cost=6)

        redeem_reward(db, reward.id)

        assert get_common_balance(db) == 4
        # Pooled balance, seen from either child, reflects the same debit.
        assert get_balance(db, "child2") == 4


class TestUndoRedeemReward:
    def test_undo_refunds_the_coins(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.coins import award_coin, get_balance
        from app.services.rewards import create_reward, redeem_reward, undo_redeem_reward

        award_coin(db, "child1", "occ-1", coin_value=10)
        reward = create_reward(db, "child1", title="A", coin_cost=4)
        redeem_reward(db, reward.id)

        undo_redeem_reward(db, reward.id)

        assert get_balance(db, "child1") == 10

    def test_undo_clears_redeemed_at(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, redeem_reward, undo_redeem_reward

        reward = create_reward(db, "child1", title="A", coin_cost=1)
        redeem_reward(db, reward.id)

        restored = undo_redeem_reward(db, reward.id)

        assert restored.redeemed_at is None

    def test_undo_on_never_redeemed_reward_raises(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import RewardNotRedeemedError, create_reward, undo_redeem_reward

        reward = create_reward(db, "child1", title="A", coin_cost=1)

        with pytest.raises(RewardNotRedeemedError):
            undo_redeem_reward(db, reward.id)

    def test_undo_restores_original_position(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import (
            create_reward,
            list_rewards,
            redeem_reward,
            undo_redeem_reward,
        )

        first = create_reward(db, "child1", title="A", coin_cost=1)
        second = create_reward(db, "child1", title="B", coin_cost=2)
        redeem_reward(db, first.id)

        undo_redeem_reward(db, first.id)

        assert [r.id for r in list_rewards(db, "child1")] == [first.id, second.id]
