"""Unit tests for Settings/ChildConfig parsing (backend/app/core/config.py).

Constructs Settings via direct kwargs rather than env vars/files — pydantic-settings
only captures undeclared CHILD_N_* fields into model_extra when reading an actual .env
FILE, not from process env vars alone (see the comment on ENV_FILE in config.py), so
passing kwargs directly is the simplest way to exercise model_post_init in isolation.
"""

from app.core.config import Settings


def test_a_child_without_a_google_file_is_a_built_in_lists_child():
    """The file is optional since built-in lists (ADR-0063): a household without Google
    names none."""
    settings = Settings(_env_file=None, child_1_id="child1", child_1_name="Lina")

    assert [(c.id, c.token_file) for c in settings.children] == [("child1", "")]


def test_an_old_child_block_parses():
    settings = Settings(
        _env_file=None,
        child_1_id="child1",
        child_1_token_file="token.json",
    )

    assert len(settings.children) == 1
    assert settings.children[0].token_file == "token.json"
