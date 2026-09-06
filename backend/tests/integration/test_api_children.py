"""
Integration tests for children-related API endpoints.

To run just this file:
    pytest tests/integration/test_api_children.py -v
"""
import pytest


class TestListChildren:
    """GET /children"""

    def test_returns_configured_children(self, client):
        pytest.skip("Enable after children router is registered in main.py")
        response = client.get("/children")
        assert response.status_code == 200
        ids = [c["id"] for c in response.json()]
        assert "child1" in ids
        assert "child2" in ids


class TestGetChildCoins:
    """GET /children/{child_id}/coins"""

    def test_returns_coin_balance(self, client):
        pytest.skip("Enable after children router + coins model are implemented")
        response = client.get("/children/child1/coins")
        assert response.status_code == 200
        assert "balance" in response.json()

    def test_unknown_child_returns_404(self, client):
        pytest.skip("Enable after children router is registered in main.py")
        response = client.get("/children/unknown/coins")
        assert response.status_code == 404
