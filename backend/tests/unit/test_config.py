"""Unit tests for Settings/ChildConfig parsing (backend/app/core/config.py).

Constructs Settings via direct kwargs rather than env vars/files — pydantic-settings
only captures undeclared CHILD_N_* fields into model_extra when reading an actual .env
FILE, not from process env vars alone (see the comment on ENV_FILE in config.py), so
passing kwargs directly is the simplest way to exercise model_post_init in isolation.
"""
import pytest

from app.core.config import Settings


def test_child_missing_credentials_file_raises():
    with pytest.raises(ValueError, match="CHILD_1_CREDENTIALS_FILE"):
        Settings(_env_file=None, child_1_id="child1", child_1_token_file="token.json")


def test_child_missing_token_file_raises():
    with pytest.raises(ValueError, match="CHILD_1_TOKEN_FILE"):
        Settings(_env_file=None, child_1_id="child1", child_1_credentials_file="creds.json")


def test_child_with_both_credentials_and_token_parses():
    settings = Settings(
        _env_file=None,
        child_1_id="child1",
        child_1_credentials_file="creds.json",
        child_1_token_file="token.json",
    )

    assert len(settings.children) == 1
    assert settings.children[0].credentials_file == "creds.json"
    assert settings.children[0].token_file == "token.json"


def test_child_giphy_keywords_parses_space_separated_list():
    settings = Settings(
        _env_file=None,
        child_1_id="child1",
        child_1_credentials_file="creds.json",
        child_1_token_file="token.json",
        child_1_giphy_keywords="ferrari class lamborgini",
    )

    assert settings.children[0].giphy_keywords == ["ferrari", "class", "lamborgini"]


def test_child_giphy_keywords_defaults_to_empty_list():
    settings = Settings(
        _env_file=None,
        child_1_id="child1",
        child_1_credentials_file="creds.json",
        child_1_token_file="token.json",
    )

    assert settings.children[0].giphy_keywords == []
