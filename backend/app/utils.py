"""
Pure, side-effect-free helpers shared across services.

Every public function here has a doctest so behaviour is self-documenting
and automatically verified by `pytest --doctest-modules`.

Pattern (from Jose Morales Aragon, "Pipelines need tests too"):
  - Put all logic in regular Python functions.
  - Embed the expected inputs/outputs directly in the docstring.
  - pytest runs the examples as tests; no separate test file needed.
"""
from __future__ import annotations

import re
from typing import NamedTuple

_TIME_HINT_RE = re.compile(
    r"\b(?:à|a|vers|avant|apr[eè]s)\b\s+([01]?\d|2[0-3])h([0-5]\d)?(?!\d)",
    re.IGNORECASE,
)


def extract_time_hint(title: str) -> tuple[int, int] | None:
    """Best-effort (hour, minute) parsed out of a task title's own text.

    Google Tasks carries no structured time-of-day field — its `due` timestamp
    is always midnight UTC even for a task titled "avant 20h" (ADR-0009 is
    superseded for exactly this reason). A parent writing a time straight into
    the title is common, so this is a text heuristic used only to place the
    task in the right band on screen — not authoritative data, and it never
    changes what's actually stored or sent to Google.

    Only recognized when introduced by a clock-time preposition (à/vers/avant/
    après) — a bare "Nh" elsewhere in the title is almost always a duration
    ("Piano 1h", "30 minutes de vélo"), not a time-of-day, and used to be
    misread as one, badging plain chores with a bogus scheduled time.

    >>> extract_time_hint("Plus de bruit après 21h")
    (21, 0)
    >>> extract_time_hint("Devoirs avant 20h30")
    (20, 30)
    >>> extract_time_hint("Debout à 7h")
    (7, 0)
    >>> extract_time_hint("Ranger sa chambre") is None
    True
    >>> extract_time_hint("Lire 30 minutes") is None
    True
    >>> extract_time_hint("Piano 1h") is None
    True
    >>> extract_time_hint("Vélo pendant 1h30") is None
    True
    """
    match = _TIME_HINT_RE.search(title)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2)) if match.group(2) else 0
    return hour, minute


# Weekday letters, indexed Monday(0)..Sunday(6) — matching `date.weekday()` — so a
# parent can write either the French or the English initial at each position and
# both mean the same day. A position holds its day's own letter (case-insensitive)
# to mark it active, or "-" to mark it inactive; there's no separate "which
# language" flag; a position is just checked against both alphabets.
_DAY_LETTERS_FR = "LMMJVSD"  # Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche
_DAY_LETTERS_EN = "MTWTFSS"  # Monday Tuesday Wednesday Thursday Friday Saturday Sunday
_DAY_NAMES_FR = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")

# Every day active, in French letters — the suggested day-code for a list that
# currently has none at all (old-format lists ran every day, with no way to opt
# a list out of a given weekday).
_DEFAULT_DAY_CODE = "LMMJVSD"


def parse_day_code(code: str) -> frozenset[int] | None:
    """Parse a 7-letter weekday code (Monday..Sunday) into the set of active
    weekday indices (0=Monday..6=Sunday, matching `date.weekday()`). Each
    position accepts either the French or the English initial for that day
    (case-insensitive), or "-" for an inactive day. Returns None if `code`
    isn't exactly 7 characters or holds a letter that doesn't belong at its
    position in either alphabet.

    >>> sorted(parse_day_code("LM-JV--"))
    [0, 1, 3, 4]
    >>> sorted(parse_day_code("MT-TF--"))
    [0, 1, 3, 4]
    >>> sorted(parse_day_code("LMMJVSD"))
    [0, 1, 2, 3, 4, 5, 6]
    >>> parse_day_code("-------")
    frozenset()
    >>> parse_day_code("LMXJV--") is None
    True
    >>> parse_day_code("LM-JV-") is None
    True
    """
    if len(code) != 7:
        return None
    active: set[int] = set()
    for i, char in enumerate(code):
        if char == "-":
            continue
        if char.upper() in (_DAY_LETTERS_FR[i], _DAY_LETTERS_EN[i]):
            active.add(i)
        else:
            return None
    return frozenset(active)


_LIST_TITLE_RE = re.compile(
    r"^(?P<daycode>[A-Za-z-]{7})\s*-\s*(?P<child>[^-]+?)\s*-\s*(?P<label>.+)$"
)


def parse_list_title(title: str) -> tuple[str, frozenset[int], str] | None:
    """Parse a Google Tasks list title following the "DAYCODE - Childname - Label"
    convention (DAYCODE per `parse_day_code`). Returns (child_name,
    active_weekdays, label), or None if the title doesn't follow that shape
    (e.g. an old pre-ADR-0019 list, or a stray list with an unrelated name) —
    callers fall back to other matching/display strategies, and
    `diagnose_list_title` explains the mismatch to the parent.

    There is deliberately no time-of-day segment any more (ADR-0019) — Google
    Tasks has no per-task time field, so repeating one on every task in a list
    added nothing a parent couldn't already read from the task's own title.

    >>> child, days, label = parse_list_title("LM-JV-- - Lina - En se levant le matin")
    >>> child, sorted(days), label
    ('Lina', [0, 1, 3, 4], 'En se levant le matin')
    >>> child, days, label = parse_list_title("LMMJVSD - Hugo - Devoirs - Maths")
    >>> child, sorted(days), label
    ('Hugo', [0, 1, 2, 3, 4, 5, 6], 'Devoirs - Maths')
    >>> parse_list_title("Lina - 07:30 - En se levant le matin") is None
    True
    >>> parse_list_title("Lina - Chores") is None
    True
    >>> parse_list_title("Random list") is None
    True
    >>> parse_list_title("LMXJV-- - Lina - Invalid day code") is None
    True
    """
    match = _LIST_TITLE_RE.match(title)
    if not match:
        return None
    active_days = parse_day_code(match.group("daycode"))
    if active_days is None:
        return None
    return match.group("child").strip(), active_days, match.group("label").strip()


class ListTitleIssue(NamedTuple):
    """Why a Google Tasks list title doesn't comply with the DAYCODE convention,
    and a ready-to-paste compliant replacement — surfaced to parents in the
    kiosk (a plain nudge) and Admin (this detail) so a list keeps working
    (backward-compatible matching) while making clear how to fix it."""

    reason: str
    suggestion: str
    # `reason` as a code and its values, which Admin writes in the household's language (ADR-0051).
    code: str = ""
    params: dict[str, str | int] | None = None


def _day_code_problems(code: str) -> list[str]:
    if len(code) != 7:
        return [
            (
                f"le code des jours doit compter exactement 7 lettres, une par jour de "
                f"Lundi à Dimanche : « {code} » en compte {len(code)}"
            )
        ]
    problems = []
    for i, char in enumerate(code):
        if char == "-":
            continue
        if char.upper() not in (_DAY_LETTERS_FR[i], _DAY_LETTERS_EN[i]):
            problems.append(
                f"position {i + 1} ({_DAY_NAMES_FR[i]}) : « {char} » n'est pas reconnu — "
                f"utilisez « {_DAY_LETTERS_FR[i]} » (ou « {_DAY_LETTERS_EN[i]} » en anglais) "
                f"pour activer ce jour, ou « - » pour le désactiver"
            )
    return problems


def diagnose_list_title(title: str, child_name: str) -> ListTitleIssue | None:
    """Explain why `title` doesn't follow the "DAYCODE - Childname - Label"
    convention (ADR-0019), with a suggested compliant rename — or None if it
    already does. Only meant to be called on a list that already matched
    `child_name` some other way (see `gtasks_sync._list_matches_child`), so
    the suggestion can reuse that child's name and whatever label text the
    old title already carried.

    >>> diagnose_list_title("LM-JV-- - Lina - En se levant le matin", "Lina") is None
    True
    >>> diagnose_list_title("Lina - 07:30 - En se levant le matin", "Lina").suggestion
    'LMMJVSD - Lina - En se levant le matin'
    >>> diagnose_list_title("Lina - Chores", "Lina").suggestion
    'LMMJVSD - Lina - Chores'
    >>> issue = diagnose_list_title("LM-JQ-- - Lina - Devoirs", "Lina")
    >>> issue.suggestion
    'LMMJVSD - Lina - Devoirs'
    >>> "position 5 (Vendredi)" in issue.reason
    True
    """
    if parse_list_title(title) is not None:
        return None

    segments = [s.strip() for s in title.split(" - ")]

    # Old "Childname - HH:MM - Label" convention (pre-ADR-0019): the hour used
    # to be repeated on every task in the list, which Google Tasks can't store
    # per-task anyway — the fix is just to add the day-code, dropping the hour.
    if len(segments) >= 3 and re.fullmatch(r"\d{2}:\d{2}", segments[1]):
        label = " - ".join(segments[2:])
        return ListTitleIssue(
            reason=(
                "Cette liste utilise encore l'ancienne convention avec une heure "
                "répétée sur chaque tâche. Google Tasks ne permet pas d'enregistrer "
                "une heure par tâche : l'heure n'est plus utilisée, il manque "
                "seulement le code des jours au début du titre."
            ),
            suggestion=f"{_DEFAULT_DAY_CODE} - {child_name} - {label}",
            code="old_time_format",
        )

    # Looks like an attempted day-code (letters/dashes only) but not this
    # child's own name — diagnose the code itself rather than the generic
    # "missing day-code" message below.
    if (
        segments
        and re.fullmatch(r"[A-Za-z-]+", segments[0])
        and segments[0].strip().lower() != child_name.strip().lower()
    ):
        problems = _day_code_problems(segments[0])
        if problems:
            label = " - ".join(segments[2:]) if len(segments) > 2 else "Nom de la tâche"
            return ListTitleIssue(
                reason=f"Le code des jours « {segments[0]} » n'est pas valide : "
                + "; ".join(problems) + ".",
                suggestion=f"{_DEFAULT_DAY_CODE} - {child_name} - {label}",
                code="day_code_length" if len(segments[0]) != 7 else "day_code_letters",
                params={"dayCode": segments[0], "length": len(segments[0])},
            )

    # Old bare "Childname - Label" convention, or anything else unrecognized.
    label = " - ".join(segments[1:]) if len(segments) > 1 else title
    return ListTitleIssue(
        reason=(
            "Cette liste ne commence pas par le code des 7 jours (Lundi à "
            "Dimanche). Le format attendu est « CODEJOURS - Prénom - Nom de "
            "la tâche », par exemple « LM-JV-- - Lina - Ranger sa chambre »."
        ),
        suggestion=f"{_DEFAULT_DAY_CODE} - {child_name} - {label}",
        code="no_day_code",
    )


def make_occurrence_id(event_id: str, date: str) -> str:
    """Return the idempotency key for one task occurrence (ADR-0005).

    >>> make_occurrence_id("evt_abc", "2026-08-31")
    'evt_abc_2026-08-31'
    >>> make_occurrence_id("recurring_xyz", "2026-09-01")
    'recurring_xyz_2026-09-01'
    """
    return f"{event_id}_{date}"


def split_evenly(total: int, n: int) -> list[int]:
    """Split `total` as evenly as possible across `n` shares.

    Equal split via `divmod`; any remainder goes to the first shares in
    order rather than being dropped. Used to divide a daily GIF download
    quota across children (`services/gifs.py`) and an offline export's GIF
    count across children (`services/offline_export.py`, ADR-0045).

    >>> split_evenly(90, 2)
    [45, 45]
    >>> split_evenly(90, 4)
    [23, 23, 22, 22]
    >>> split_evenly(5, 0)
    []
    """
    if n <= 0:
        return []
    base, remainder = divmod(total, n)
    return [base + 1 if i < remainder else base for i in range(n)]


