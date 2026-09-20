import pytest

from app.textnorm import keyword_pattern, normalize


def test_normalize_strips_accents_case_and_hyphens():
    assert normalize("Histoire-Géographie") == "histoire geographie"
    assert normalize("  ÉQUATION   du\n second degré ") == "equation du second degre"


def test_normalize_handles_ligatures_and_curly_apostrophes():
    assert normalize("Cœur de l’œuvre") == "coeur de l'oeuvre"


@pytest.mark.parametrize(
    "keyword,text",
    [
        ("équation", "resoudre les equations suivantes"),  # accent lost + plural
        ("maths", "les Maths."),
        ("histoire géographie", normalize("HISTOIRE-GÉOGRAPHIE")),  # hyphen vs space
        ("droits et devoirs", "les droits   et\ndevoirs"),  # OCR line breaks
        ("droit à l'image", normalize("Droit à l’image")),
        ("cours", "le cours de math"),
    ],
)
def test_keyword_matches_despite_ocr_and_typography_differences(keyword, text):
    assert keyword_pattern(keyword).search(normalize(text))


@pytest.mark.parametrize(
    "keyword,text",
    [
        ("eps", "un esprit sceptique"),  # inside another word
        ("aire", "la grammaire francaise"),
        ("ion", "une question de motivation"),
        ("math", "des mathematiques"),  # prefix of a longer word
    ],
)
def test_keyword_never_matches_inside_another_word(keyword, text):
    assert not keyword_pattern(keyword).search(normalize(text))


def test_empty_keyword_is_rejected():
    with pytest.raises(ValueError):
        keyword_pattern("  - ")
