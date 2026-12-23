import pytest

from app.core.config import Settings


def _settings(tmp_path, text):
    env = tmp_path / ".env"
    env.write_text(text, encoding="utf-8")
    return Settings(_env_file=env)


def test_children_with_a_gap(tmp_path):
    s = _settings(tmp_path, "FAMILYSAFETY_CHILD_2_ID=child2\nFAMILYSAFETY_CHILD_2_MEMBER_ID=9000000000000002\n")
    assert [(c.id, c.member_id) for c in s.children] == [("child2", "9000000000000002")]
    assert s.child("child1") is None


@pytest.mark.parametrize("text", [
    "FAMILYSAFETY_CHILD_1_ID=child1\n",
    "FAMILYSAFETY_CHILD_1_ID=child1\nFAMILYSAFETY_CHILD_1_MEMBER_ID=kid@example.test\n",
])
def test_a_wrong_old_line_is_skipped(tmp_path, text):
    assert _settings(tmp_path, text).children == []


def test_a_wrong_setting_stops_the_module(tmp_path):
    with pytest.raises(ValueError):
        _settings(tmp_path, "FAMILYSAFETY_GRANT_METHOD=weekly\n")
