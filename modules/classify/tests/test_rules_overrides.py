import pytest

from app.classifier import classify
from app.rules import Child, RulesError, default_rules, describe_subjects, rules_from_data
from app.textnorm import normalize


def subject(rules, name):
    return next(s for s in rules.subjects if s.name == name)


def test_remove_drops_a_built_in_word_and_it_stops_counting():
    text = "Le volume d'un cylindre et le volume d'un cône, calculer le volume."
    before = classify(text, default_rules())
    assert before.subject and before.subject.name == "Mathématiques"

    rules = rules_from_data({"subjects": {"Mathématiques": {"remove": ["volume"]}}})

    assert "volume" not in subject(rules, "Mathématiques").keywords
    assert classify(text, rules).subject is None


def test_remove_ignores_accents_and_case():
    rules = rules_from_data({"subjects": {"Mathématiques": {"remove": ["PÉRIMÈTRE"]}}})

    assert "périmètre" not in subject(rules, "Mathématiques").keywords


def test_remove_applies_to_words_that_were_added_too():
    data = {"subjects": {"Chorale": {"strong": ["chorale", "choeur"], "remove": ["choeur"]}}}

    assert subject(rules_from_data(data), "Chorale").strong == ("chorale",)


def test_remove_can_take_a_strong_word_as_well_as_a_keyword():
    rules = rules_from_data({"subjects": {"Mathématiques": {"remove": ["math", "aire"]}}})

    maths = subject(rules, "Mathématiques")
    assert "math" not in maths.strong and "aire" not in maths.keywords
    assert "maths" in maths.strong, "only the named words go"


def test_remove_must_be_a_list_of_words():
    with pytest.raises(RulesError, match="list of non-empty strings"):
        rules_from_data({"subjects": {"Mathématiques": {"remove": "volume"}}})


@pytest.mark.parametrize(
    "data,fragment",
    [
        ("not a table", "expected a table"),
        ({"subject": {}}, "unknown section"),
        ({"subjects": {"X": {"keywrods": ["a"]}}}, "unknown key"),
    ],
)
def test_rules_from_data_rejects_what_it_would_silently_ignore(data, fragment):
    with pytest.raises(RulesError, match=fragment):
        rules_from_data(data)


def test_a_nickname_from_the_rules_lets_a_child_be_recognised():
    rules = rules_from_data(
        {"children": [{"id": "t", "names": ["Lili"]}]}, [Child("t", ("Lina Martin",))]
    )

    (child,) = rules.children
    assert set(child.names) == {"Lina Martin", "Lili"}
    result = classify("Bulletin trimestriel de Lili : conseil de classe, moyenne générale.", rules)
    assert result.child is not None and result.child.child_id == "t"


# --- describe_subjects: what Admin shows must be what the engine does ---------------


def test_with_no_overrides_every_builtin_word_is_shown_untouched():
    described = describe_subjects({})

    assert [s["name"] for s in described][:3] == [
        "Mathématiques",
        "Français",
        "Histoire-Géographie",
    ]
    assert all(s["builtin"] and not s["customised"] for s in described)
    assert all(
        w["source"] == "builtin" and not w["removed"]
        for s in described
        for w in s["strong"] + s["keywords"]
    )


def test_removed_and_custom_words_are_marked():
    data = {
        "subjects": {
            "Mathématiques": {"keywords": ["sinus"], "remove": ["volume"]},
            "Chorale": {"strong": ["chorale"]},
        }
    }

    described = {s["name"]: s for s in describe_subjects(data)}

    maths = described["Mathématiques"]
    assert maths["customised"]
    volume = next(w for w in maths["keywords"] if w["word"] == "volume")
    assert volume["removed"] and volume["source"] == "builtin"
    sinus = next(w for w in maths["keywords"] if w["word"] == "sinus")
    assert sinus["source"] == "custom" and not sinus["removed"]
    assert described["Chorale"]["builtin"] is False
    assert list(described)[-1] == "Chorale", "custom subjects come after the built-in ones"


def test_replace_shows_every_built_in_word_as_gone():
    data = {"subjects": {"EPS": {"replace": True, "strong": ["gym"]}}}

    eps = next(s for s in describe_subjects(data) if s["name"] == "EPS")

    assert all(w["removed"] for w in eps["strong"] if w["source"] == "builtin")
    assert [w["word"] for w in eps["strong"] if w["source"] == "custom"] == ["gym"]


@pytest.mark.parametrize(
    "data",
    [
        {},
        {
            "subjects": {
                "Mathématiques": {"remove": ["volume", "Aire"], "keywords": ["sinus", "aire"]}
            }
        },
        {"subjects": {"EPS": {"replace": True, "strong": ["gym"], "remove": ["gym"]}}},
        {
            "subjects": {
                "Chorale": {"strong": ["chorale"], "keywords": ["concert"], "remove": ["concert"]}
            }
        },
        {"subjects": {"SVT": {"strong": ["biologie"], "keywords": ["cellule", "atome"]}}},
    ],
)
def test_the_screens_live_words_are_exactly_the_engines_words(data):
    rules = rules_from_data(data)

    for described in describe_subjects(data):
        live_strong = {normalize(w["word"]) for w in described["strong"] if not w["removed"]}
        live_keywords = {normalize(w["word"]) for w in described["keywords"] if not w["removed"]}
        actual = subject(rules, described["name"])
        assert live_strong == {normalize(w) for w in actual.strong}, described["name"]
        assert live_keywords == {normalize(w) for w in actual.keywords}, described["name"]
