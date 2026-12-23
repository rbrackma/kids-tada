import pytest

from app.core.config import Settings
from tests.conftest import CHILD


def _settings(**env):
    return Settings(_env_file=None, **env)


def test_reads_indexed_child_blocks_with_gaps():
    s = _settings(steam_child_2_id="child2", steam_child_2_steamid=CHILD)
    assert [(c.id, c.steamid) for c in s.children] == [("child2", CHILD)]


@pytest.mark.parametrize("line", [{}, {"steam_child_1_steamid": "cool_kid_42"}])
def test_a_wrong_old_line_is_skipped(line):
    assert _settings(steam_child_1_id="child1", **line).children == []


def test_the_households_time_zone_is_enough(monkeypatch):
    monkeypatch.setenv("TIMEZONE", "Europe/Berlin")
    assert _settings().steam_timezone == "Europe/Berlin"
    monkeypatch.setenv("STEAM_TIMEZONE", "Europe/Rome")  # set by someone before ADR-0078
    assert _settings().steam_timezone == "Europe/Rome"


def test_grant_method_default_and_validation():
    assert _settings().steam_grant_method == "temporary"
    with pytest.raises(ValueError, match="STEAM_GRANT_METHOD"):
        _settings(steam_grant_method="approve_playtime")  # refused by Steam in the spike
