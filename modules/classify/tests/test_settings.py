from pathlib import Path

import pytest

from app.settings import Settings, SettingsError


def test_defaults():
    s = Settings.from_env({})

    assert s.scan_dir == Path("/scans")
    assert s.backend_url == "" and s.poll_interval == 30 and s.min_file_age == 5
    assert s.timezone == "Europe/Paris"


def test_blank_values_fall_back_to_defaults_and_a_trailing_slash_is_trimmed():
    env = {"CLASSIFY_POLL_SECONDS": "", "CLASSIFY_BACKEND_URL": "http://backend:8000/"}

    s = Settings.from_env(env)

    assert s.poll_interval == 30 and s.backend_url == "http://backend:8000"


@pytest.mark.parametrize(
    "env", [{"CLASSIFY_POLL_SECONDS": "soon"}, {"CLASSIFY_POLL_SECONDS": "-1"}]
)
def test_bad_numbers_fail_loudly(env):
    with pytest.raises(SettingsError):
        Settings.from_env(env)


def test_the_owner_of_new_folders_is_optional_but_validated():
    assert Settings.from_env({}).output_uid is None
    s = Settings.from_env({"CLASSIFY_OUTPUT_UID": "1026", "CLASSIFY_OUTPUT_GID": "100"})
    assert (s.output_uid, s.output_gid) == (1026, 100)
    for bad in ({"CLASSIFY_OUTPUT_UID": "root"}, {"CLASSIFY_OUTPUT_GID": "-5"}):
        with pytest.raises(SettingsError):
            Settings.from_env(bad)
