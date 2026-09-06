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

_TIME_HINT_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3])h([0-5]\d)?(?!\d)")


def extract_time_hint(title: str) -> tuple[int, int] | None:
    """Best-effort (hour, minute) parsed out of a task title's own text.

    Google Tasks carries no structured time-of-day field — its `due` timestamp
    is always midnight UTC even for a task titled "avant 20h" (ADR-0009 is
    superseded for exactly this reason). A parent writing a time straight into
    the title is common, so this is a text heuristic used only to place the
    task in the right band on screen — not authoritative data, and it never
    changes what's actually stored or sent to Google.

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
    """
    match = _TIME_HINT_RE.search(title)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2)) if match.group(2) else 0
    return hour, minute


_LIST_TITLE_RE = re.compile(r"^(?P<child>[^-]+?)\s*-\s*(?P<time>\d{2}:\d{2})\s*-\s*(?P<label>.+)$")


def parse_list_title(title: str) -> tuple[str, str, str] | None:
    """Parse a Google Tasks list title following the "Childname - HH:MM - Freetext"
    convention. Returns (child_name, "HH:MM", freetext), or None if the title
    doesn't follow that shape (e.g. an old-format list, or a stray list with an
    unrelated name) — callers fall back to other matching/display strategies.

    >>> parse_list_title("Lina - 08:00 - Réveil")
    ('Lina', '08:00', 'Réveil')
    >>> parse_list_title("Hugo - 20:30 - Devoirs - Maths")
    ('Hugo', '20:30', 'Devoirs - Maths')
    >>> parse_list_title("Lina - Chores") is None
    True
    >>> parse_list_title("Random list") is None
    True
    >>> parse_list_title("Lina - 25:00 - Invalid hour") is None
    True
    """
    match = _LIST_TITLE_RE.match(title)
    if not match:
        return None
    hour, minute = match.group("time").split(":")
    if not (0 <= int(hour) <= 23 and 0 <= int(minute) <= 59):
        return None
    return match.group("child").strip(), match.group("time"), match.group("label").strip()


def make_occurrence_id(event_id: str, date: str) -> str:
    """Return the idempotency key for one task occurrence (ADR-0005).

    >>> make_occurrence_id("evt_abc", "2026-08-31")
    'evt_abc_2026-08-31'
    >>> make_occurrence_id("recurring_xyz", "2026-09-01")
    'recurring_xyz_2026-09-01'
    """
    return f"{event_id}_{date}"


