import pytest

from app.classifier import (
    NEEDS_CHILD,
    NEEDS_REVIEW,
    NEEDS_SUBJECT,
    NO_TEXT,
    READY,
    classify,
)
from app.rules import Child, default_rules

MATHS_TEST = """\
Contrôle de mathématiques n°3 — 5e B
Nom : MARTIN Lina          Date : 12/11

Exercice 1 : résoudre les équations suivantes.
Exercice 2 : calculer l'aire et le périmètre du triangle ABC.
Exercice 3 : simplifier chaque fraction.
"""

CANTEEN_LETTER = """\
Chers parents,
Nous vous informons que la facture de cantine du mois de novembre est disponible.
Merci de régler l'inscription à la restauration scolaire avant le 30 du mois.
La direction
"""

ENGLISH_PAGE = (
    "Unit 4 - My weekend. Read the text and answer the questions. "
    "Last Saturday my brother and I went to the park with our friends and we had a picnic. "
    "It was a sunny day and the children were playing football when it started to rain. "
    "They ran to the house because they did not have their umbrellas. "
    "What did you do at the weekend? Write five sentences about it."
)


def test_a_maths_test_is_filed_under_maths_for_the_right_child(rules):
    result = classify(MATHS_TEST, rules)

    assert result.status == READY
    assert result.child.child_id == "lina"
    assert result.subject.name == "Mathématiques"
    assert result.doc_type.name == "Contrôle"
    assert any("en-tête" in e for e in result.subject.evidence)


def test_the_reasons_explain_the_decision(rules):
    reasons = " | ".join(classify(MATHS_TEST, rules).reasons)

    assert "child lina" in reasons
    assert "Mathématiques:" in reasons and "équation" in reasons


def test_ocr_that_lost_every_accent_still_classifies(rules):
    result = classify(MATHS_TEST.encode("ascii", "ignore").decode(), rules)

    assert result.subject.name == "Mathématiques"


def test_a_word_in_the_title_outweighs_the_same_word_buried_in_the_body(rules):
    filler = "Lorem ipsum dolor sit amet. " * 30
    in_title = classify("Fiche sur les fractions\n" + filler, rules)
    in_body = classify(filler + "\nFiche sur les fractions", rules)

    assert in_title.subject is not None and in_title.subject.name == "Mathématiques"
    assert in_body.subject is None, "one weak word deep in the body is not enough on its own"


def test_repeating_a_word_helps_less_and_less(rules):
    filler = "Lorem ipsum dolor sit amet. " * 30
    once = classify(filler + "équation", rules)
    ten = classify(filler + "équation " * 10, rules)

    once_score = next(
        (s.score for s in [once.subject, *once.alternatives] if s and s.name == "Mathématiques"), 0
    )
    ten_score = next(
        (s.score for s in [ten.subject, *ten.alternatives] if s and s.name == "Mathématiques"), 0
    )
    assert once_score < ten_score < 10 * once_score


def test_one_weak_word_in_the_body_is_noise_not_a_suggestion(rules):
    filler = "Lorem ipsum dolor sit amet. " * 30

    result = classify(filler + "équation", rules)

    assert result.subject is None


def test_a_letter_about_the_canteen_is_administrative(rules):
    result = classify(CANTEEN_LETTER, rules)

    assert result.subject.name == "Administratif"
    assert result.status == NEEDS_CHILD  # no child is named in it


def test_a_page_of_english_is_recognised_as_english_class_without_any_keyword(rules):
    result = classify(ENGLISH_PAGE, rules)

    assert result.subject.name == "Anglais"
    assert "mostly in en" in " ".join(result.subject.evidence)


def test_a_french_text_quoting_a_little_english_is_not_english_class(rules):
    text = (
        "Aujourd'hui nous avons visité le musée avec la classe. Les élèves ont regardé "
        "les tableaux et le guide nous a expliqué que cette œuvre est très ancienne. "
        "Sur l'affiche on pouvait lire the end. Les enfants sont rentrés à la maison "
        "avec leurs parents et ils ont raconté leur journée. Chers parents, la sortie "
        "scolaire du mois prochain nécessite une autorisation signée."
    )

    result = classify(text, rules)

    assert result.subject is None or result.subject.name != "Anglais"


def test_a_short_language_snippet_is_too_little_to_call_a_language(rules):
    assert classify("Unit 4: the weekend. Read the text.", rules).subject is None


@pytest.mark.parametrize(
    "text",
    [
        "MARTIN Lina",  # French forms put the surname first
        "Nom : Lina Martin",
        "Prénom : Lina",  # first name alone is enough
    ],
)
def test_a_child_is_recognised_however_the_name_is_written(text, rules):
    filler = " Bulletin trimestriel, conseil de classe, moyenne générale."
    result = classify(text + filler, rules)

    assert result.child is not None and result.child.child_id == "lina"


def test_siblings_sharing_a_surname_are_told_apart_by_first_name(rules):
    result = classify("Élève : Jade Martin. Bulletin trimestriel, conseil de classe.", rules)

    assert result.child.child_id == "jade"


def test_a_nickname_counts_as_a_first_name(rules):
    result = classify("Jaja - bulletin trimestriel, conseil de classe, moyenne générale.", rules)

    assert result.child.child_id == "jade"


def test_a_shared_surname_alone_is_not_enough_to_pick_a_child(rules):
    result = classify("Famille Martin. Bulletin trimestriel, conseil de classe.", rules)

    assert result.child is None
    assert {c.child_id for c in result.child_candidates} == {"lina", "jade"}


def test_a_document_naming_both_children_is_ambiguous_not_guessed(rules):
    result = classify("Lettre à Lina et Jade : bulletin trimestriel, conseil de classe.", rules)

    assert result.child is None
    assert len(result.child_candidates) == 2
    assert "ambiguous" in " ".join(result.reasons)


def test_a_forced_child_wins_even_with_no_name_and_a_rival_named(rules):
    forced = default_rules(
        [Child("lina", ("Lina Martin",), forced=True), Child("jade", ("Jade Martin",))]
    )

    result = classify("Lettre à Jade : bulletin trimestriel, conseil de classe.", forced)

    assert result.child.child_id == "lina"
    assert result.child_candidates == ()
    assert "règle" in " ".join(result.reasons)


def test_a_forced_child_is_ready_once_a_subject_is_also_found(rules):
    forced = default_rules([Child("lina", ("Lina Martin",), forced=True)])

    result = classify(MATHS_TEST, forced)

    assert (result.child.child_id, result.subject.name, result.status) == (
        "lina",
        "Mathématiques",
        READY,
    )


def test_a_forced_child_without_a_matched_subject_still_needs_one(rules):
    forced = default_rules([Child("lina", ("Lina Martin",), forced=True)])

    result = classify("Bonjour, un petit mot sans aucun rapport avec l'école, merci.", forced)

    assert result.child.child_id == "lina"
    assert result.subject is None
    assert result.status == NEEDS_SUBJECT


def test_a_teachers_mention_of_a_first_name_inside_a_longer_word_is_ignored():
    rules = default_rules([Child("leo", ("Léo Durand",))])

    result = classify(
        "Le Léopard des neiges — cours de SVT sur les espèces et l'écosystème.", rules
    )

    assert result.child is None


def test_no_children_configured_means_no_child_but_the_subject_is_still_proposed():
    result = classify(MATHS_TEST, default_rules([]))

    assert result.child is None and result.subject.name == "Mathématiques"
    assert result.status == NEEDS_CHILD


def test_status_says_what_still_needs_a_person(rules):
    assert classify(MATHS_TEST, rules).status == READY
    assert classify(CANTEEN_LETTER, rules).status == NEEDS_CHILD
    assert (
        classify("Lina Martin. " + "Lorem ipsum dolor sit amet. " * 5, rules).status
        == NEEDS_SUBJECT
    )
    assert classify("Lorem ipsum dolor sit amet, consectetur elit.", rules).status == NEEDS_REVIEW


@pytest.mark.parametrize("text", ["", "   \n ", "ab cd"])
def test_a_page_without_readable_text_is_reported_as_such(text, rules):
    result = classify(text, rules)

    assert result.status == NO_TEXT and result.subject is None and result.child is None


def test_a_clear_document_is_more_confident_than_a_mixed_one(rules):
    clear = classify(MATHS_TEST, rules)
    mixed = classify(
        "Physique et mathématiques : équation, énergie, force, atome, molécule, fraction.",
        rules,
    )

    assert clear.confidence > mixed.confidence
    assert 0 < mixed.confidence <= clear.confidence <= 1


def test_alternatives_are_the_runners_up_and_never_the_winner(rules):
    result = classify(
        "Physique et mathématiques : équation, énergie, force, atome, molécule, fraction.",
        rules,
    )

    assert result.subject.name not in {a.name for a in result.alternatives}
    assert result.alternatives, "a mixed document should show what else it looked like"


def test_a_corrige_of_a_test_is_a_corrige_not_a_test(rules):
    text = "Corrigé du contrôle de mathématiques n°3\nExercice 1 : équation, fraction."
    result = classify(text, rules)

    assert result.doc_type.name == "Corrigé"


def test_a_plain_sheet_of_exercises_is_exercices(rules):
    text = "Fiche d'exercices : fractions\nExercice 1 : simplifier. Exercice 2 : comparer."
    result = classify(text, rules)

    assert result.doc_type.name == "Exercices"


def test_a_document_that_is_no_known_type_has_none(rules):
    assert classify(CANTEEN_LETTER, rules).doc_type is None


def test_the_languages_the_loader_accepts_are_exactly_the_ones_the_classifier_can_detect():
    from app.classifier import _LANGUAGE_SETS
    from app.taxonomy import DETECTABLE_LANGUAGES

    assert set(_LANGUAGE_SETS) - {"fr"} == DETECTABLE_LANGUAGES
