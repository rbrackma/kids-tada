import pytest

from app.core.config import Settings


def _settings(tmp_path, text):
    env = tmp_path / ".env"
    env.write_text(text, encoding="utf-8")
    return Settings(_env_file=env)


def test_a_wrong_setting_stops_the_module(tmp_path):
    with pytest.raises(ValueError):
        _settings(tmp_path, "FAMILYSAFETY_GRANT_METHOD=weekly\n")
