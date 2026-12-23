import pytest

from app.core.config import Settings


def _settings(**env):
    return Settings(_env_file=None, **env)


def test_the_households_time_zone_is_enough(monkeypatch):
    monkeypatch.setenv("TIMEZONE", "Europe/Berlin")
    assert _settings().steam_timezone == "Europe/Berlin"
    monkeypatch.setenv("STEAM_TIMEZONE", "Europe/Rome")  # set by someone before ADR-0078
    assert _settings().steam_timezone == "Europe/Rome"


def test_grant_method_default_and_validation():
    assert _settings().steam_grant_method == "temporary"
    with pytest.raises(ValueError, match="STEAM_GRANT_METHOD"):
        _settings(steam_grant_method="approve_playtime")  # refused by Steam in the spike
