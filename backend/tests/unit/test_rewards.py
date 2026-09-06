"""
Unit tests for the reward and redemption service (app/services/rewards.py).

Flow under test:
  request_redemption → coins on hold → parent approves/denies → coins deducted/released

To run just this file:
    pytest tests/unit/test_rewards.py -v
"""
import pytest


class TestRequestRedemption:
    def test_redemption_is_created_as_pending(self, db):
        from app.services.rewards import request_redemption
        pytest.skip("Enable after models + rewards.py are implemented")
        # TODO: call request_redemption → status == "pending"

    def test_coins_are_placed_on_hold(self, db):
        from app.services.rewards import request_redemption
        pytest.skip("Enable after models + rewards.py are implemented")
        # TODO: assert available coins decreased, held coins increased

    def test_insufficient_coins_raises_error(self, db):
        from app.services.rewards import request_redemption
        pytest.skip("Enable after models + rewards.py are implemented")
        # TODO: child with 0 coins requests a 5-coin reward → ValueError or 400


class TestApproveRedemption:
    def test_approved_deducts_coins(self, db):
        from app.services.rewards import approve_redemption, request_redemption
        pytest.skip("Enable after models + rewards.py are implemented")
        # TODO: request → approve → assert coins decreased by reward.coin_cost

    def test_approved_sets_status(self, db):
        from app.services.rewards import approve_redemption, request_redemption
        pytest.skip("Enable after models + rewards.py are implemented")
        # TODO: request → approve → status == "approved"


class TestDenyRedemption:
    def test_denied_releases_held_coins(self, db):
        from app.services.rewards import deny_redemption, request_redemption
        pytest.skip("Enable after models + rewards.py are implemented")
        # TODO: request → deny → held coins released, balance unchanged

    def test_denied_sets_status(self, db):
        from app.services.rewards import deny_redemption, request_redemption
        pytest.skip("Enable after models + rewards.py are implemented")
        # TODO: request → deny → status == "denied"
