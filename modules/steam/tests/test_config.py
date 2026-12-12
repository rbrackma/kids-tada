import pytest

from app.core.config import Settings
from tests.conftest import CHILD


def _settings(**env):
    return Settings(_env_file=None, **env)


def test_reads_indexed_child_blocks_with_gaps():
    s = _settings(steam_child_2_id="child2", steam_child_2_steamid=CHILD)
    assert [(c.id, c.steamid) for c in s.children] == [("child2", CHILD)]


def test_steamid_is_required():
    with pytest.raises(ValueError, match="STEAMID is required"):
        _settings(steam_child_1_id="child1")


def test_rejects_an_account_name_instead_of_a_steamid():
    with pytest.raises(ValueError, match="SteamID64"):
        _settings(steam_child_1_id="child1", steam_child_1_steamid="cool_kid_42")


def test_grant_method_default_and_validation():
    assert _settings().steam_grant_method == "temporary"
    with pytest.raises(ValueError, match="STEAM_GRANT_METHOD"):
        _settings(steam_grant_method="approve_playtime")  # refused by Steam in the spike
