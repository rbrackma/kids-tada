"""Cookie bootstrap: the FAMILYLINK_INITIAL_COOKIE one-time seed (ADR-0046,
flagged for review by end of 2026 -- see app/core/config.py's docstring), and
FamilyLinkClient.get_catalog's parsing of the raw appsandusage shape.
"""

import pytest

from app.services.familylink_client import FamilyLinkClient, bootstrap_cookie_from_env


def test_seeds_the_file_when_none_exists_yet(tmp_path):
    path = tmp_path / "cookie.txt"

    wrote = bootstrap_cookie_from_env(path, "SID=abc; SAPISID=def")

    assert wrote is True
    assert path.read_text(encoding="utf-8") == "SID=abc; SAPISID=def"


def test_never_overwrites_an_existing_cookie_file(tmp_path):
    """A cookie refreshed through POST /admin/cookie must survive a restart --
    otherwise a stale .env value would silently clobber it."""
    path = tmp_path / "cookie.txt"
    path.write_text("SID=fresh-from-admin-endpoint", encoding="utf-8")

    wrote = bootstrap_cookie_from_env(path, "SID=stale-from-env")

    assert wrote is False
    assert path.read_text(encoding="utf-8") == "SID=fresh-from-admin-endpoint"


def test_does_nothing_when_no_initial_cookie_is_configured(tmp_path):
    path = tmp_path / "subdir" / "cookie.txt"

    wrote = bootstrap_cookie_from_env(path, "")

    assert wrote is False
    assert not path.exists()


def test_creates_parent_directories(tmp_path):
    path = tmp_path / "data" / "cookie.txt"

    assert bootstrap_cookie_from_env(path, "SID=abc") is True
    assert path.read_text(encoding="utf-8") == "SID=abc"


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
