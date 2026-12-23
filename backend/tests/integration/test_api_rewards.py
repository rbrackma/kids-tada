"""
Integration tests for the reward catalog API endpoints (app/api/rewards.py).

Uses the FastAPI TestClient (see conftest.py for the `client` fixture) with an
isolated in-memory DB and a monkeypatched children list — no Google Tasks
involved, so no mocking needed there.

To run just this file:
    pytest tests/integration/test_api_rewards.py -v
"""
import pytest


class RewardTestChildren:
    def __init__(self, session_factory):
        self.session_factory = session_factory


@pytest.fixture
def reward_children(monkeypatch):
    """Two children, neither pooled by default — override coin_pool per test
    via monkeypatch.setitem(settings.__pydantic_private__, "_children", ...) if a test needs it."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app import models  # noqa: F401 — register models on Base before create_all
    from app.core.config import ChildConfig, settings
    from app.db.session import Base, get_db
    from app.main import app

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Child 1", "", "#f6bf26", "creds.json", "token1.json"),
        ChildConfig("child2", "Child 2", "", "#4285f4", "creds.json", "token2.json"),
    ])

    yield RewardTestChildren(TestSession)

    app.dependency_overrides.clear()


class TestListAndCreateReward:
    """GET/POST /children/{child_id}/rewards"""

    def test_empty_list_for_new_child(self, client, reward_children):
        response = client.get("/children/child1/rewards")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_reward_returns_it(self, client, reward_children):
        response = client.post(
            "/children/child1/rewards", json={"title": "Movie night", "coin_cost": 5}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["title"] == "Movie night"
        assert body["coin_cost"] == 5
        assert body["position"] == 0
        assert body["redeemed"] is False
        assert body["affordable"] is False

    def test_created_reward_is_listed(self, client, reward_children):
        client.post("/children/child1/rewards", json={"title": "Movie night", "coin_cost": 5})

        response = client.get("/children/child1/rewards")
        assert [r["title"] for r in response.json()] == ["Movie night"]

    def test_unknown_child_returns_404(self, client, reward_children):
        response = client.post("/children/ghost/rewards", json={"title": "X", "coin_cost": 1})
        assert response.status_code == 404

    def test_non_positive_cost_returns_400(self, client, reward_children):
        response = client.post("/children/child1/rewards", json={"title": "X", "coin_cost": 0})
        assert response.status_code == 400

    def test_affordable_reflects_current_balance(self, client, reward_children):
        session = reward_children.session_factory()
        try:
            from app.models import CoinTransaction
            session.add(CoinTransaction(
                child_id="child1", task_occurrence_id=None, amount=5, reason="bonus",
            ))
            session.commit()
        finally:
            session.close()

        client.post("/children/child1/rewards", json={"title": "Cheap", "coin_cost": 3})
        client.post("/children/child1/rewards", json={"title": "Expensive", "coin_cost": 10})

        response = client.get("/children/child1/rewards")
        by_title = {r["title"]: r["affordable"] for r in response.json()}
        assert by_title == {"Cheap": True, "Expensive": False}


class TestUpdateReward:
    """PATCH /rewards/{reward_id}"""

    def test_update_title_and_cost(self, client, reward_children):
        created = client.post(
            "/children/child1/rewards", json={"title": "A", "coin_cost": 1}
        ).json()

        response = client.patch(f"/rewards/{created['id']}", json={"title": "B", "coin_cost": 9})

        assert response.status_code == 200
        assert response.json()["title"] == "B"
        assert response.json()["coin_cost"] == 9

    def test_unknown_reward_returns_404(self, client, reward_children):
        response = client.patch("/rewards/999", json={"title": "B"})
        assert response.status_code == 404


class TestDeleteReward:
    """DELETE /rewards/{reward_id}"""

    def test_delete_unredeemed_reward(self, client, reward_children):
        created = client.post(
            "/children/child1/rewards", json={"title": "A", "coin_cost": 1}
        ).json()

        response = client.delete(f"/rewards/{created['id']}")
        assert response.status_code == 204
        assert client.get("/children/child1/rewards").json() == []

    def test_history_is_empty_the_day_a_reward_is_used(self, client, reward_children):
        created = client.post("/rewards/common", json={"title": "A", "coin_cost": 1})
        owner = "common" if created.status_code == 200 else "child1"
        if owner == "child1":
            created = client.post("/children/child1/rewards", json={"title": "A", "coin_cost": 1})
        client.post(f"/rewards/{created.json()['id']}/redeem")

        assert client.get("/rewards/history", params={"owner_id": owner, "limit": 11}).json() == []
        assert client.delete("/rewards/history", params={"owner_id": owner}).json() == {"deleted": 0}

    def test_delete_a_used_reward(self, client, reward_children):
        created = client.post(
            "/children/child1/rewards", json={"title": "A", "coin_cost": 1}
        ).json()
        client.post(f"/rewards/{created['id']}/redeem")
        listed = client.get("/children/child1/rewards", params={"scope": "current"}).json()
        assert [r["id"] for r in listed] == [created["id"]] and listed[0]["redeemed_at"]

        response = client.delete(f"/rewards/{created['id']}")
        assert response.status_code == 204
        assert client.get("/children/child1/rewards").json() == []


class TestMoveReward:
    """POST /rewards/{reward_id}/move"""

    def test_move_down_reorders_the_list(self, client, reward_children):
        first = client.post("/children/child1/rewards", json={"title": "A", "coin_cost": 1}).json()
        second = client.post("/children/child1/rewards", json={"title": "B", "coin_cost": 2}).json()

        response = client.post(f"/rewards/{first['id']}/move", json={"direction": "down"})

        assert response.status_code == 200
        assert [r["id"] for r in response.json()] == [second["id"], first["id"]]


class TestRedeemAndUndoReward:
    """POST /rewards/{reward_id}/redeem and /rewards/{reward_id}/undo-redeem"""

    def test_redeem_greys_out_the_reward(self, client, reward_children):
        created = client.post(
            "/children/child1/rewards", json={"title": "A", "coin_cost": 1}
        ).json()

        response = client.post(f"/rewards/{created['id']}/redeem")

        assert response.status_code == 200
        assert response.json()["redeemed"] is True

    def test_redeem_debits_the_balance(self, client, reward_children):
        session = reward_children.session_factory()
        try:
            from app.models import CoinTransaction
            session.add(CoinTransaction(
                child_id="child1", task_occurrence_id=None, amount=10, reason="bonus",
            ))
            session.commit()
        finally:
            session.close()

        created = client.post(
            "/children/child1/rewards", json={"title": "A", "coin_cost": 4}
        ).json()
        client.post(f"/rewards/{created['id']}/redeem")

        # Balance is now 10 - 4 = 6: exactly affordable at 6, not at 7.
        at_balance = client.post("/children/child1/rewards", json={"title": "B", "coin_cost": 6}).json()
        above_balance = client.post("/children/child1/rewards", json={"title": "C", "coin_cost": 7}).json()
        assert at_balance["affordable"] is True
        assert above_balance["affordable"] is False

    def test_double_redeem_returns_409(self, client, reward_children):
        created = client.post(
            "/children/child1/rewards", json={"title": "A", "coin_cost": 1}
        ).json()
        client.post(f"/rewards/{created['id']}/redeem")

        response = client.post(f"/rewards/{created['id']}/redeem")
        assert response.status_code == 409

    def test_undo_redeem_restores_it(self, client, reward_children):
        created = client.post(
            "/children/child1/rewards", json={"title": "A", "coin_cost": 1}
        ).json()
        client.post(f"/rewards/{created['id']}/redeem")

        response = client.post(f"/rewards/{created['id']}/undo-redeem")

        assert response.status_code == 200
        assert response.json()["redeemed"] is False

    def test_undo_redeem_without_prior_redeem_returns_409(self, client, reward_children):
        created = client.post(
            "/children/child1/rewards", json={"title": "A", "coin_cost": 1}
        ).json()

        response = client.post(f"/rewards/{created['id']}/undo-redeem")
        assert response.status_code == 409


class TestCommonBucketRewards:
    """GET/POST /rewards/common"""

    def test_requires_a_configured_pool(self, client, reward_children):
        response = client.post("/rewards/common", json={"title": "Family trip", "coin_cost": 50})
        assert response.status_code == 400

    def test_created_when_pool_configured(self, client, reward_children, monkeypatch):
        from app.core.config import ChildConfig, settings
        monkeypatch.setitem(settings.__pydantic_private__, "_children", [
            ChildConfig("child1", "Child 1", "", "#f6bf26", "creds.json", "token1.json", coin_pool=True),
            ChildConfig("child2", "Child 2", "", "#4285f4", "creds.json", "token2.json", coin_pool=True),
        ])

        response = client.post("/rewards/common", json={"title": "Family trip", "coin_cost": 50})
        assert response.status_code == 200
        assert response.json()["child_id"] == "common"

        listed = client.get("/rewards/common")
        assert [r["title"] for r in listed.json()] == ["Family trip"]
