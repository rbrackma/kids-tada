"""The FAMILYLINK_CHILD_N_* parsing in app/core/config.py.

Regression coverage for a real bug: a household whose first child has no
Family Link account (only CHILD_2 does) got zero children configured,
because the original loop counted up from N=1 and stopped at the first
gap instead of scanning for every N actually present.
"""

from app.core.config import Settings


def _settings(**extra) -> Settings:
    # extra() is the model_extra dict model_post_init reads from; bypass the
    # .env file entirely so this test is isolated from whatever's on disk.
    return Settings(_env_file=None, **extra)


def test_a_child_block_starting_at_2_with_no_child_1_is_still_picked_up():
    settings = _settings(
        familylink_child_2_id="child2",
        familylink_child_2_person_id="12345",
        familylink_child_2_devices="Chromebook:dev-abc",
        familylink_child_2_apps="ANTON:com.example.game",
    )

    assert [c.id for c in settings.children] == ["child2"]
    child = settings.child("child2")
    assert child.person_id == "12345"
    assert child.devices == {"chromebook": "dev-abc"}
    assert child.apps == {"anton": "com.example.game"}


def test_a_gap_in_the_middle_does_not_hide_children_after_it():
    settings = _settings(
        familylink_child_1_id="child1",
        familylink_child_1_person_id="111",
        # no child 2
        familylink_child_3_id="child3",
        familylink_child_3_person_id="333",
    )

    assert sorted(c.id for c in settings.children) == ["child1", "child3"]


def test_no_child_blocks_at_all_is_still_fine():
    assert _settings().children == []


def test_a_child_missing_its_person_id_is_a_clear_error():
    import pytest

    with pytest.raises(ValueError, match="FAMILYLINK_CHILD_2_PERSON_ID"):
        _settings(familylink_child_2_id="child2")
