"""
Integration tests for the reward and redemption API endpoints.

To run just this file:
    pytest tests/integration/test_api_rewards.py -v
"""
import pytest


class TestListRewards:
    """GET /rewards"""

    def test_returns_list(self, client):
        pytest.skip("Enable after rewards router is registered in main.py")
        response = client.get("/rewards")
        assert response.status_code == 200
        assert isinstance(response.json(), list)


class TestRequestRedemption:
    """POST /children/{child_id}/redemptions"""

    def test_creates_pending_redemption(self, client):
        pytest.skip("Enable after redemptions router is implemented")
        response = client.post(
            "/children/child1/redemptions",
            json={"reward_id": 1},
        )
        assert response.status_code == 201
        assert response.json()["status"] == "pending"

    def test_insufficient_coins_returns_400(self, client):
        pytest.skip("Enable after redemptions router is implemented")
        response = client.post(
            "/children/child1/redemptions",
            json={"reward_id": 999},  # assume very expensive
        )
        assert response.status_code == 400


class TestApproveRedemption:
    """POST /redemptions/{id}/approve (admin only path)"""

    def test_approve_sets_status(self, client):
        pytest.skip("Enable after admin redemptions router is implemented")
        response = client.post("/redemptions/1/approve")
        assert response.status_code == 200
        assert response.json()["status"] == "approved"


class TestDenyRedemption:
    """POST /redemptions/{id}/deny"""

    def test_deny_sets_status(self, client):
        pytest.skip("Enable after admin redemptions router is implemented")
        response = client.post("/redemptions/1/deny")
        assert response.status_code == 200
        assert response.json()["status"] == "denied"
