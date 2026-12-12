"""
Integration tests for the countdown pressure-timer API endpoints (app/api/countdowns.py).

Uses the FastAPI TestClient (see conftest.py for the `client` fixture) with an
isolated in-memory DB and a monkeypatched children list — no Google Tasks
involved, so no mocking needed there (same pattern as test_api_rewards.py).

To run just this file:
    pytest tests/integration/test_api_countdowns.py -v
"""
from typing import ClassVar

import pytest


class CountdownTestChildren:
    def __init__(self, session_factory):
        self.session_factory = session_factory


def _make_fixture(pool: bool):
    @pytest.fixture
    def _fixture(monkeypatch):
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
            ChildConfig("child1", "Child 1", "", "#f6bf26", "creds.json", "token1.json", coin_pool=pool),
            ChildConfig("child2", "Child 2", "", "#4285f4", "creds.json", "token2.json", coin_pool=pool),
        ])

        yield CountdownTestChildren(TestSession)

        app.dependency_overrides.clear()

    return _fixture


countdown_children = _make_fixture(pool=False)
pooled_countdown_children = _make_fixture(pool=True)


class TestStartCountdownEndpoint:
    """POST /countdowns"""

    def test_admin_starts_countdown_for_one_child(self, client, countdown_children):
        response = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "Arrête la tablette",
            "duration_seconds": 300, "penalty_coins": 2,
        })
        assert response.status_code == 200
        body = response.json()
        assert body["child_id"] == "child1"
        assert body["pool"] is False
        assert body["label"] == "Arrête la tablette"
        assert body["duration_seconds"] == 300
        assert body["grace_seconds"] == 60
        assert body["penalty_coins"] == 2
        assert body["acknowledged"] is False
        assert body["penalty_applied"] is False
        assert body["cancelled"] is False

    def test_unknown_child_returns_404(self, client, countdown_children):
        response = client.post("/countdowns", json={
            "child_id": "ghost", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        })
        assert response.status_code == 404

    def test_pool_without_any_pooled_child_returns_400(self, client, countdown_children):
        response = client.post("/countdowns", json={
            "child_id": None, "pool": True, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        })
        assert response.status_code == 400

    def test_pool_countdown_with_pooled_children(self, client, pooled_countdown_children):
        response = client.post("/countdowns", json={
            "child_id": None, "pool": True, "label": "Au lit", "duration_seconds": 120, "penalty_coins": 1,
        })
        assert response.status_code == 200
        body = response.json()
        assert body["pool"] is True
        assert body["child_id"] is None


class TestGetChildCountdownEndpoint:
    """GET /children/{child_id}/countdown"""

    def test_returns_null_when_no_countdown(self, client, countdown_children):
        response = client.get("/children/child1/countdown")
        assert response.status_code == 200
        assert response.json() is None

    def test_returns_the_active_countdown(self, client, countdown_children):
        client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        })

        response = client.get("/children/child1/countdown")
        assert response.status_code == 200
        assert response.json()["label"] == "x"

    def test_not_visible_to_a_different_child(self, client, countdown_children):
        client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        })

        response = client.get("/children/child2/countdown")
        assert response.status_code == 200
        assert response.json() is None

    def test_pool_countdown_visible_to_both_pooled_children(self, client, pooled_countdown_children):
        client.post("/countdowns", json={
            "child_id": None, "pool": True, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        })

        assert client.get("/children/child1/countdown").json()["pool"] is True
        assert client.get("/children/child2/countdown").json()["pool"] is True

    def test_unknown_child_returns_404(self, client, countdown_children):
        response = client.get("/children/ghost/countdown")
        assert response.status_code == 404


class TestAcknowledgeCountdownEndpoint:
    """POST /children/{child_id}/countdowns/{id}/acknowledge"""

    def test_owner_can_acknowledge(self, client, countdown_children):
        countdown_id = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        }).json()["id"]

        response = client.post(f"/children/child1/countdowns/{countdown_id}/acknowledge")
        assert response.status_code == 200
        body = response.json()
        assert body["countdown"]["acknowledged"] is True
        assert body["balance"] == 0

    def test_wrong_child_returns_403(self, client, countdown_children):
        countdown_id = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        }).json()["id"]

        response = client.post(f"/children/child2/countdowns/{countdown_id}/acknowledge")
        assert response.status_code == 403

    def test_double_acknowledge_returns_409(self, client, countdown_children):
        countdown_id = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        }).json()["id"]

        client.post(f"/children/child1/countdowns/{countdown_id}/acknowledge")
        response = client.post(f"/children/child1/countdowns/{countdown_id}/acknowledge")
        assert response.status_code == 409

    def test_unknown_countdown_returns_404(self, client, countdown_children):
        response = client.post("/children/child1/countdowns/999/acknowledge")
        assert response.status_code == 404


class TestCancelCountdownEndpoint:
    """POST /countdowns/{id}/cancel"""

    def test_admin_cancels_a_live_countdown(self, client, countdown_children):
        countdown_id = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        }).json()["id"]

        response = client.post(f"/countdowns/{countdown_id}/cancel")
        assert response.status_code == 200
        assert response.json()["cancelled"] is True

        # A cancelled countdown must stop showing on the kiosk immediately.
        assert client.get("/children/child1/countdown").json() is None

    def test_cancel_after_acknowledge_returns_409(self, client, countdown_children):
        countdown_id = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        }).json()["id"]
        client.post(f"/children/child1/countdowns/{countdown_id}/acknowledge")

        response = client.post(f"/countdowns/{countdown_id}/cancel")
        assert response.status_code == 409


class TestEnforceCountdownEndpoint:
    """POST /countdowns/{id}/enforce"""

    def test_admin_enforces_penalty_on_a_live_countdown(self, client, countdown_children):
        countdown_id = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "Pas écouté", "duration_seconds": 60, "penalty_coins": 3,
        }).json()["id"]

        response = client.post(f"/countdowns/{countdown_id}/enforce")
        assert response.status_code == 200
        body = response.json()
        assert body["countdown"]["penalty_applied"] is True
        assert body["countdown"]["penalty_source"] == "enforced"
        assert body["balance"] == -3

    def test_admin_can_override_an_already_acknowledged_countdown(self, client, countdown_children):
        """The core ask: acknowledging in time doesn't stop a parent from
        still deciding the penalty applies (e.g. tapped in anger, didn't comply)."""
        countdown_id = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 3,
        }).json()["id"]
        client.post(f"/children/child1/countdowns/{countdown_id}/acknowledge")

        response = client.post(f"/countdowns/{countdown_id}/enforce")
        assert response.status_code == 200
        assert response.json()["countdown"]["penalty_applied"] is True

    def test_double_enforce_returns_409(self, client, countdown_children):
        countdown_id = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "x", "duration_seconds": 60, "penalty_coins": 1,
        }).json()["id"]
        client.post(f"/countdowns/{countdown_id}/enforce")

        response = client.post(f"/countdowns/{countdown_id}/enforce")
        assert response.status_code == 409

    def test_unknown_countdown_returns_404(self, client, countdown_children):
        response = client.post("/countdowns/999/enforce")
        assert response.status_code == 404


class TestListCountdownsEndpoint:
    """GET /countdowns — admin history view"""

    def test_lists_every_countdown_newest_first(self, client, countdown_children):
        first = client.post("/countdowns", json={
            "child_id": "child1", "pool": False, "label": "a", "duration_seconds": 60, "penalty_coins": 1,
        }).json()
        second = client.post("/countdowns", json={
            "child_id": "child2", "pool": False, "label": "b", "duration_seconds": 60, "penalty_coins": 1,
        }).json()

        response = client.get("/countdowns")
        assert response.status_code == 200
        ids = [c["id"] for c in response.json()]
        assert ids == [second["id"], first["id"]]


class TestSuperHeroEnabledEndpoint:
    """PUT /children/{child_id}/super-hero — take a child off the kiosk picker."""

    _KIOSK: ClassVar[dict] = {"pool": False, "label": "Arrête", "duration_seconds": 60, "penalty_coins": 1, "source": "kiosk"}

    def _flags(self, client) -> dict[str, bool]:
        return {c["id"]: c["super_hero_enabled"] for c in client.get("/config").json()["children"]}

    def test_every_child_is_enabled_by_default(self, client, countdown_children):
        assert self._flags(client) == {"child1": True, "child2": True}

    def test_disable_then_re_enable(self, client, countdown_children):
        assert client.put("/children/child1/super-hero", json={"enabled": False}).status_code == 200
        assert self._flags(client) == {"child1": False, "child2": True}
        # idempotent both ways
        assert client.put("/children/child1/super-hero", json={"enabled": False}).status_code == 200
        assert client.put("/children/child1/super-hero", json={"enabled": True}).status_code == 200
        assert client.put("/children/child1/super-hero", json={"enabled": True}).status_code == 200
        assert self._flags(client) == {"child1": True, "child2": True}

    def test_unknown_child_returns_404(self, client, countdown_children):
        assert client.put("/children/ghost/super-hero", json={"enabled": False}).status_code == 404

    def test_kiosk_cannot_start_for_disabled_child(self, client, countdown_children):
        client.put("/children/child1/super-hero", json={"enabled": False})
        assert client.post("/countdowns", json={**self._KIOSK, "child_id": "child1"}).status_code == 403
        assert client.post("/countdowns", json={**self._KIOSK, "child_id": "child2"}).status_code == 200

    def test_admin_can_still_start_for_disabled_child(self, client, countdown_children):
        client.put("/children/child1/super-hero", json={"enabled": False})
        response = client.post("/countdowns", json={**self._KIOSK, "child_id": "child1", "source": "admin"})
        assert response.status_code == 200

    def test_kiosk_pool_refused_only_when_every_pooled_child_is_disabled(self, client, pooled_countdown_children):
        pool = {**self._KIOSK, "pool": True, "child_id": None}
        client.put("/children/child1/super-hero", json={"enabled": False})
        assert client.post("/countdowns", json=pool).status_code == 200
        client.put("/children/child2/super-hero", json={"enabled": False})
        assert client.post("/countdowns", json=pool).status_code == 403


class TestSuperHeroImageEndpoint:
    """PUT /children/{child_id}/super-hero-image — picture (or text only) per child and mode."""

    def _images(self, client) -> dict[str, dict[str, str]]:
        return {c["id"]: c["super_hero_images"] for c in client.get("/config").json()["children"]}

    def test_defaults(self, client, countdown_children):
        default = {"stop": "super-stop", "listen": "super-listen"}
        assert self._images(client) == {"child1": default, "child2": default}

    def test_pick_an_image_and_text_only_per_child(self, client, countdown_children):
        assert client.put("/children/child1/super-hero-image", json={"mode": "listen", "image": "super-elephant"}).status_code == 200
        assert client.put("/children/child2/super-hero-image", json={"mode": "stop", "image": "none"}).status_code == 200
        assert client.put("/children/child2/super-hero-image", json={"mode": "listen", "image": "none"}).status_code == 200
        assert self._images(client) == {
            "child1": {"stop": "super-stop", "listen": "super-elephant"},
            "child2": {"stop": "none", "listen": "none"},
        }
        # change again (update, not insert)
        assert client.put("/children/child1/super-hero-image", json={"mode": "listen", "image": "super-listen"}).status_code == 200
        assert self._images(client)["child1"]["listen"] == "super-listen"

    def test_image_not_offered_for_mode_returns_400(self, client, countdown_children):
        assert client.put("/children/child1/super-hero-image", json={"mode": "stop", "image": "super-elephant"}).status_code == 400
        assert client.put("/children/child1/super-hero-image", json={"mode": "stop", "image": "nope"}).status_code == 400

    def test_bad_mode_returns_422(self, client, countdown_children):
        assert client.put("/children/child1/super-hero-image", json={"mode": "x", "image": "none"}).status_code == 422

    def test_unknown_child_returns_404(self, client, countdown_children):
        assert client.put("/children/ghost/super-hero-image", json={"mode": "stop", "image": "none"}).status_code == 404
