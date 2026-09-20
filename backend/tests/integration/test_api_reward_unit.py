"""GET/PUT /admin/reward-unit, and GET /config carrying it alongside the
children list (ADR-0036).
"""
from app.services.reward_unit import InvalidRewardUnitError


def test_read_reward_unit_reads_through_the_service_layer(client, monkeypatch):
    monkeypatch.setattr("app.api.reward_unit.get_reward_unit", lambda _db: "star")

    response = client.get("/admin/reward-unit")

    assert response.status_code == 200
    assert response.json() == {"unit": "star"}


def test_write_reward_unit_round_trips_through_the_endpoint(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.reward_unit.update_reward_unit", lambda _db, unit: unit
    )

    response = client.put("/admin/reward-unit", json={"unit": "heart"})

    assert response.status_code == 200
    assert response.json() == {"unit": "heart"}


def test_write_reward_unit_rejects_an_unsupported_unit(client, monkeypatch):
    def boom(_db, _unit):
        raise InvalidRewardUnitError("diamond")

    monkeypatch.setattr("app.api.reward_unit.update_reward_unit", boom)

    response = client.put("/admin/reward-unit", json={"unit": "diamond"})

    assert response.status_code == 422


def test_config_carries_the_reward_unit(client, monkeypatch):
    monkeypatch.setattr("app.services.reward_unit.get_reward_unit", lambda _db: "heart")

    response = client.get("/config")

    assert response.status_code == 200
    assert response.json()["reward_unit"] == "heart"
