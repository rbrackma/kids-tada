from pathlib import Path

import pytest

from app.classifier import classify
from app.rules import Child, RulesError, default_rules, load_rules
from app.taxonomy import DEFAULT_SUBJECTS


def write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "classify.toml"
    path.write_text(body, encoding="utf-8")
    return path


def subject(rules, name):
    return next(s for s in rules.subjects if s.name == name)


def test_no_file_means_the_built_in_words():
    rules = load_rules(None)

    assert rules.subjects == DEFAULT_SUBJECTS
    assert rules.children == ()


def test_children_come_from_the_file_and_the_command_line_and_merge_by_id(tmp_path):
    path = write(tmp_path, '[[children]]\nid = "lina"\nnames = ["Lina Martin"]\n')

    rules = load_rules(path, [Child("lina", ("Lili",)), Child("jade", ("Jade Martin",))])

    by_id = {c.id: c.names for c in rules.children}
    assert by_id == {"lina": ("Lina Martin", "Lili"), "jade": ("Jade Martin",)}


def test_a_subject_in_the_file_extends_the_built_in_words(tmp_path):
    path = write(tmp_path, '[subjects."Mathématiques"]\nkeywords = ["théorème de Pythagore"]\n')

    maths = subject(load_rules(path), "Mathématiques")

    builtin = subject(default_rules(), "Mathématiques")
    assert "théorème de Pythagore" in maths.keywords
    assert set(builtin.keywords) <= set(maths.keywords)
    assert maths.strong == builtin.strong


def test_a_subject_name_matches_regardless_of_accents_and_case(tmp_path):
    path = write(tmp_path, '[subjects."mathematiques"]\nkeywords = ["sinus"]\n')

    rules = load_rules(path)

    assert [s.name for s in rules.subjects].count("Mathématiques") == 1
    assert "sinus" in subject(rules, "Mathématiques").keywords


def test_a_new_subject_is_added_after_the_built_ins(tmp_path):
    path = write(tmp_path, '[subjects."Chorale"]\nstrong = ["chorale"]\n')

    rules = load_rules(path)

    assert rules.subjects[-1].name == "Chorale"
    assert (
        classify(
            "Répétition de chorale du jeudi, chorale de l'école, programme.", rules
        ).subject.name
        == "Chorale"
    )


def test_replace_discards_the_built_in_words(tmp_path):
    path = write(tmp_path, '[subjects."EPS"]\nreplace = true\nstrong = ["gym"]\n')

    eps = subject(load_rules(path), "EPS")

    assert eps.strong == ("gym",) and eps.keywords == ()


def test_a_detectable_language_can_be_declared_for_a_new_subject(tmp_path):
    path = write(
        tmp_path,
        '[subjects."Néerlandais"]\nstrong = ["néerlandais"]\nlanguage = "de"\n',
    )

    assert subject(load_rules(path), "Néerlandais").language == "de"


def test_a_child_can_be_forced_without_naming_any_alias(tmp_path):
    path = write(tmp_path, '[[children]]\nid = "lina"\nforced = true\n')

    rules = load_rules(path, [Child("lina", ("Lina Martin",))])

    lina = next(c for c in rules.children if c.id == "lina")
    assert lina.forced is True and lina.names == ("Lina Martin",)


def test_two_children_cannot_both_be_forced(tmp_path):
    path = write(
        tmp_path,
        '[[children]]\nid = "a"\nforced = true\n[[children]]\nid = "b"\nforced = true\n',
    )

    with pytest.raises(RulesError, match="only one child can have"):
        load_rules(path)


def test_a_language_that_could_never_be_detected_is_an_error_not_a_silent_no_op(tmp_path):
    path = write(
        tmp_path,
        '[subjects."Italien"]\nstrong = ["italien"]\nlanguage = "it"\n',
    )

    with pytest.raises(RulesError, match="cannot be detected"):
        load_rules(path)


@pytest.mark.parametrize(
    "body,fragment",
    [
        ('[subjects."Maths"]\nkeywrods = ["x"]\n', "unknown key"),  # typo must not pass silently
        ('[subject."Maths"]\nkeywords = ["x"]\n', "unknown section"),
        ('[subjects."Maths"]\nkeywords = "not a list"\n', "list of non-empty strings"),
        ('[subjects]\nMaths = "oops"\n', "must be a table"),
        ('[[children]]\nid = "a"\n', "needs an `id` and a non-empty `names`"),
        ('[[children]]\nid = "a"\nnames = ["A"]\nage = 12\n', "unknown key"),
        ("this is = = not toml", "not valid TOML"),
    ],
)
def test_mistakes_in_the_file_fail_loudly(tmp_path, body, fragment):
    with pytest.raises(RulesError, match=fragment):
        load_rules(write(tmp_path, body))


def test_a_missing_file_is_an_error_not_silently_the_defaults(tmp_path):
    with pytest.raises(RulesError, match="does not exist"):
        load_rules(tmp_path / "nope.toml")
