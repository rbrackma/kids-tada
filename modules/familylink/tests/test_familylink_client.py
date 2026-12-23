"""FamilyLinkClient.get_catalog's parsing of the raw appsandusage shape, and the cookie that no
longer comes from .env (ADR-0071)."""

import pytest

from app.services.familylink_client import FamilyLinkClient


def test_a_cookie_in_env_is_noticed_and_never_used(tmp_path):
    from app.core.config import Settings

    env = tmp_path / ".env"
    env.write_text("FAMILYLINK_INITIAL_COOKIE=SID=abc; SAPISID=def\n", encoding="utf-8")

    assert Settings(_env_file=env).cookie_left_in_env is True
    assert Settings(_env_file=None).cookie_left_in_env is False


def test_get_catalog_parses_devices_and_apps_sorted_by_label(monkeypatch, tmp_path):
    client = FamilyLinkClient(tmp_path / "cookie.txt")
    raw = {
        "deviceInfo": [
            {"deviceId": "device-1", "displayInfo": {"friendlyName": "Tablette"}},
            {"deviceId": "device-2", "displayInfo": {}},
        ],
        "apps": [
            {"packageName": "com.example.youtube", "title": "YouTube"},
            {"packageName": "com.example.minecraft", "title": "Minecraft"},
        ],
    }
    monkeypatch.setattr(client, "_call", lambda method, path, params=None: (200, raw))

    catalog = client.get_catalog("person-1")

    assert catalog == {
        "devices": [
            {"id": "device-1", "label": "Tablette"},
            {"id": "device-2", "label": "?"},
        ],
        "apps": [
            {"package": "com.example.minecraft", "label": "Minecraft"},
            {"package": "com.example.youtube", "label": "YouTube"},
        ],
    }


def test_get_catalog_raises_on_a_failed_call(monkeypatch, tmp_path):
    from app.services.familylink_client import FamilyLinkError

    client = FamilyLinkClient(tmp_path / "cookie.txt")
    monkeypatch.setattr(client, "_call", lambda method, path, params=None: (500, None))

    with pytest.raises(FamilyLinkError):
        client.get_catalog("person-1")
