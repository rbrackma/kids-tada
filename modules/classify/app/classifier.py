"""Decide which child and which subject a scanned document belongs to, from its text.

Deliberately not machine learning: every decision is a sum of visible keyword hits, so
"why did it file this under SVT?" always has an answer (`Classification.reasons`), and
wrong answers are fixed by editing a word list rather than retraining anything.

Two independent questions, answered differently:

- **Child** — matched by name. A name on a page is far stronger evidence than any
  vocabulary, and the household's own names are known exactly. A household can also set
  a hard rule for one child ("everything goes to Lina"), which skips name-matching
  entirely and always wins.
- **Subject** — scored from vocabulary. A word in the first lines counts double (the
  title of a document says what it is), repeated words count with diminishing returns
  (ten "équation" is not ten times the evidence of one), and text mostly in English,
  Spanish or German points at that language's class on its own.
"""

import math
import re
from dataclasses import dataclass, field

from .rules import Child, RuleSet
from .taxonomy import KEYWORD_WEIGHT, STRONG_WEIGHT, Category
from .textnorm import keyword_pattern, normalize

# Status of a classification, i.e. what still needs a human.
READY = "ready"  # child and subject both found
NEEDS_CHILD = "needs_child"
NEEDS_SUBJECT = "needs_subject"
NEEDS_REVIEW = "needs_review"  # neither found
NO_TEXT = "no_text"  # nothing readable: not OCR'd, or OCR failed

MIN_TEXT_CHARS = 20

# How many topic words go with a proposal. A hint, not a summary: enough for a child to
# recognise the sheet, few enough to fit on a card.
TOPIC_HINTS = 3

# --- subject scoring -------------------------------------------------------------
HEADER_CHARS = 400  # "the first lines"
HEADER_MULTIPLIER = 2.0
MIN_SCORE = 2.0  # below this a category is noise, not a suggestion
LANGUAGE_BOOST = 6.0
# `confidence` is share-of-evidence × strength-of-evidence; this is the score at which
# strength reaches one half.
STRENGTH_HALF_POINT = 4.0

# --- child matching --------------------------------------------------------------
NAME_FULL = 3.0  # "Lina Martin" (either order)
NAME_FIRST = 2.0  # "Lina", or a nickname
NAME_LAST = 1.0  # "Martin" — weak, siblings share it
CHILD_MIN = 2.0
CHILD_DOMINANCE = 1.5  # the winner must beat the runner-up by this factor
FORCED_SCORE = 999.0  # a hard rule, not a guess — always wins, never tied

# --- language cues ---------------------------------------------------------------
# Function words that are common in one language and rare in French. Ambiguous ones
# ("a", "on", "in", "de", "un") are left out on purpose.
_LANGUAGE_WORDS = {
    "fr": (
        "le la les des du et est une que qui dans pour par sur avec pas au aux ce ces "
        "son sa ses il elle nous vous ils sont ne se"
    ),
    "en": (
        "the and is are was were of to that this with for you they have has not but what "
        "which will would my your his her we does did how when where who there their from "
        "be been at by"
    ),
    "es": ("el los las del y es por con para una como pero muy esta este tiene yo mi su al hay"),
    "de": (
        "der die das und ist nicht ein eine ich du wir sie mit von zu den dem auf fur auch "
        "sich aber wie wird sind haben hat bin"
    ),
}
_LANGUAGE_SETS = {code: frozenset(words.split()) for code, words in _LANGUAGE_WORDS.items()}
_LANGUAGE_MIN_TOKENS = 40
_LANGUAGE_MIN_RATIO = 0.15
_LANGUAGE_OVER_FRENCH = 2.0


@dataclass(frozen=True)
class Scored:
    name: str
    score: float
    evidence: tuple[str, ...] = ()
    # The category's own vocabulary that was found, best first — the plain words, without the
    # counts and marks `evidence` adds for a parent reading the reasons. A category's name-like
    # `strong` words are left out: "mathématiques" says nothing a subject does not already.
    topics: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChildMatch:
    child_id: str
    score: float
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class Classification:
    status: str
    child: ChildMatch | None
    subject: Scored | None
    # 0..1, about the subject only. A guide for sorting suggestions, not a probability.
    confidence: float
    alternatives: tuple[Scored, ...] = ()
    doc_type: Scored | None = None
    # Set when several children matched and none clearly won.
    child_candidates: tuple[ChildMatch, ...] = ()
    text_chars: int = 0
    notes: tuple[str, ...] = field(default=())
    # Up to TOPIC_HINTS words a child can read to tell what the document is about. Only ever
    # words from a *course's* own vocabulary, never a line of the page, and none at all for
    # paperwork (a bulletin, a medical certificate): this ends up on a wall screen.
    topics: tuple[str, ...] = ()

    @property
    def reasons(self) -> list[str]:
        lines = list(self.notes)
        if self.child:
            lines.append(f"child {self.child.child_id}: {', '.join(self.child.evidence)}")
        elif self.child_candidates:
            names = ", ".join(f"{c.child_id} ({c.score:g})" for c in self.child_candidates)
            lines.append(f"child ambiguous: {names}")
        if self.subject:
            lines.append(f"{self.subject.name}: {', '.join(self.subject.evidence)}")
        return lines


def classify(text: str, rules: RuleSet) -> Classification:
    if len(text.strip()) < MIN_TEXT_CHARS:
        return Classification(NO_TEXT, None, None, 0.0, text_chars=len(text.strip()))

    norm = normalize(text)

    child, candidates = _match_child(norm, rules.children)

    language = _detect_language(norm)
    subjects = _score(norm, rules.subjects, language)
    doc_type = _pick_doc_type(_score(norm, rules.doc_types, None), rules)

    top = subjects[0] if subjects and subjects[0].score >= MIN_SCORE else None
    total = sum(s.score for s in subjects)
    confidence = 0.0
    if top:
        share = top.score / total
        strength = top.score / (top.score + STRENGTH_HALF_POINT)
        confidence = share * strength

    if child and top:
        status = READY
    elif child:
        status = NEEDS_SUBJECT
    elif top:
        status = NEEDS_CHILD
    else:
        status = NEEDS_REVIEW

    return Classification(
        status=status,
        child=child,
        subject=top,
        confidence=confidence,
        alternatives=tuple(s for s in subjects if s is not top)[:3],
        doc_type=doc_type,
        child_candidates=candidates if child is None else (),
        text_chars=len(text.strip()),
        topics=_topics_for(top, rules),
    )


def _topics_for(top: Scored | None, rules: RuleSet) -> tuple[str, ...]:
    """The words worth showing for the winning subject — none unless it is a course."""
    if top is None:
        return ()
    category = next((c for c in rules.subjects if c.name == top.name), None)
    if category is None or not category.course:
        return ()
    return top.topics[:TOPIC_HINTS]


def _pick_doc_type(scored: list[Scored], rules: RuleSet) -> Scored | None:
    """The first document type, in the rules' order, that has enough evidence.

    Not the highest score: types nest. A test is full of the word "exercice" and a
    corrigé quotes the test it answers, so the most specific type is listed first and
    wins as soon as it shows up, however often the generic word repeats.
    """
    by_name = {s.name: s for s in scored if s.score >= MIN_SCORE}
    return next((by_name[c.name] for c in rules.doc_types if c.name in by_name), None)


def _score(norm: str, categories: tuple[Category, ...], language: str | None) -> list[Scored]:
    scored = []
    for category in categories:
        score = 0.0
        evidence: list[str] = []
        found: list[tuple[float, str]] = []  # (points, word) for the plain vocabulary
        seen: set[str] = set()

        for words, weight in (
            (category.strong, STRONG_WEIGHT),
            (category.keywords, KEYWORD_WEIGHT),
        ):
            for word in words:
                key = normalize(word)
                if key in seen:
                    continue  # a word listed as both strong and plain counts once
                seen.add(key)
                matches = list(keyword_pattern(word).finditer(norm))
                if not matches:
                    continue
                points = weight * (1 + math.log(len(matches)))
                label = f"'{word}'"
                if len(matches) > 1:
                    label += f" x{len(matches)}"
                if matches[0].start() < HEADER_CHARS:
                    points *= HEADER_MULTIPLIER
                    label += " (en-tête)"
                score += points
                evidence.append(label)
                if weight == KEYWORD_WEIGHT:
                    found.append((points, word))

        if language and category.language == language:
            score += LANGUAGE_BOOST
            evidence.append(f"text mostly in {language}")

        if score > 0:
            # `sorted` is stable, so words worth the same keep the order the rules list them in.
            topics = tuple(word for _, word in sorted(found, key=lambda pair: -pair[0]))
            scored.append(Scored(category.name, score, tuple(evidence), topics))
    return sorted(scored, key=lambda s: s.score, reverse=True)


def _detect_language(norm: str) -> str | None:
    """A non-French language code if the text is clearly mostly in it, else None."""
    tokens = re.findall(r"[a-z]+", norm)
    if len(tokens) < _LANGUAGE_MIN_TOKENS:
        return None
    ratios = {
        code: sum(1 for token in tokens if token in words) / len(tokens)
        for code, words in _LANGUAGE_SETS.items()
    }
    french = ratios.pop("fr")
    code, ratio = max(ratios.items(), key=lambda item: item[1])
    if ratio >= _LANGUAGE_MIN_RATIO and ratio >= french * _LANGUAGE_OVER_FRENCH:
        return code
    return None


def _match_child(
    norm: str, children: tuple[Child, ...]
) -> tuple[ChildMatch | None, tuple[ChildMatch, ...]]:
    forced = next((child for child in children if child.forced), None)
    if forced is not None:
        return ChildMatch(forced.id, FORCED_SCORE, ("règle : toujours assigné à cet enfant",)), ()

    matches = [m for m in (_score_child(norm, child) for child in children) if m.score > 0]
    matches.sort(key=lambda m: m.score, reverse=True)
    if not matches:
        return None, ()
    best = matches[0]
    runner_up = matches[1].score if len(matches) > 1 else 0.0
    if best.score >= CHILD_MIN and best.score >= runner_up * CHILD_DOMINANCE:
        return best, ()
    return None, tuple(matches)


def _score_child(norm: str, child: Child) -> ChildMatch:
    score = 0.0
    evidence: list[str] = []
    counted: set[str] = set()

    def add(text: str, points: float, label: str) -> None:
        nonlocal score
        key = normalize(text)
        if key in counted or not keyword_pattern(text).search(norm):
            return
        counted.add(key)
        score += points
        evidence.append(label)

    for name in child.names:
        words = normalize(name).split()
        if len(words) >= 2:
            add(name, NAME_FULL, f"'{name}'")
            add(" ".join(reversed(words)), NAME_FULL, f"'{name}' (reversed)")
            add(words[0], NAME_FIRST, f"'{words[0]}'")
            add(words[-1], NAME_LAST, f"'{words[-1]}'")
        elif words:
            add(words[0], NAME_FIRST, f"'{name}'")
    return ChildMatch(child.id, score, tuple(evidence))
