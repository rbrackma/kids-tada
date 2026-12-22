"""GET /homework/provider — which school module Admin opens (ADR-0055)."""

import pytest

from app.core.config import settings


@pytest.mark.parametrize(
    "url, container, port",
    [
        ("http://kids-tada-school-pronote:8001", "kids-tada-school-pronote", 8001),
        ("http://kids-tada-school-schulmanager:8006/", "kids-tada-school-schulmanager", 8006),
    ],
)
def test_the_configured_module_is_named_with_its_port(client, monkeypatch, url, container, port):
    monkeypatch.setattr(settings, "homework_provider_url", url)

    assert client.get("/homework/provider").json() == {
        "enabled": True,
        "container": container,
        "port": port,
    }


def test_no_module_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "")

    assert client.get("/homework/provider").json() == {
        "enabled": False,
        "container": None,
        "port": None,
    }


def test_a_parent_sets_the_coins_for_homework_done_in_advance(client):
    assert client.get("/homework/settings").json() == {"ahead_bonus_coins": 1}  # nothing chosen yet

    assert client.put("/homework/settings", json={"ahead_bonus_coins": 0}).json() == {"ahead_bonus_coins": 0}
    assert client.get("/homework/settings").json() == {"ahead_bonus_coins": 0}

    for wrong in (-1, 21, "x"):
        assert client.put("/homework/settings", json={"ahead_bonus_coins": wrong}).status_code == 422
    client.put("/homework/settings", json={"ahead_bonus_coins": 1})
