"""Make scanned French text and rule keywords comparable.

OCR output and hand-written rules disagree about accents, capitals, hyphens and
apostrophes ("Histoire-Géographie" / "histoire geographie" / "HISTOIRE GÉOGRAPHIE").
Both sides go through `normalize`, so a rule written with proper French spelling still
matches a scan whose accents were lost or misread.
"""

import re
import unicodedata
from functools import cache

_DASHES = re.compile(r"[-‐‑‒–—_]+")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, strip accents, and turn hyphens and runs of whitespace into single spaces."""
    text = text.replace("œ", "oe").replace("Œ", "oe")  # œ / Œ
    text = text.replace("’", "'").replace("‘", "'")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = _DASHES.sub(" ", text.lower())
    return _SPACES.sub(" ", text).strip()


@cache
def keyword_pattern(keyword: str) -> re.Pattern[str]:
    """A whole-word matcher for `keyword` that also accepts a plural -s or -x.

    Matching is on normalized text, so "équations" in a scan finds the rule "équation".
    Word boundaries matter: "eps" must not fire inside "sceptique".
    """
    words = normalize(keyword).split()
    if not words:
        raise ValueError("empty keyword")
    body = r"\s+".join(re.escape(word) for word in words)
    return re.compile(rf"(?<![a-z0-9]){body}(?:s|x)?(?![a-z0-9])")
