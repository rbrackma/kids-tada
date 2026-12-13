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
