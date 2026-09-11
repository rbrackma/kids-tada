"""Time helpers, split by the two different clocks this module needs.

Stored timestamps are naive **UTC**, because the columns that carry a
`server_default=func.now()` get SQLite's CURRENT_TIMESTAMP, which is UTC. A
Python-side `datetime.now()` would write local time into those same columns and
quietly break any comparison between them — the sync prune compares
`last_seen_at` against a Python timestamp, so a mismatch there would delete
live homework.

Dates that a *person* reasons about ("what is due today") use the household's
configured timezone instead: the Docker image never sets TZ, so `date.today()`
would be UTC no matter where the family lives — the same failure the kiosk
backend guards against in services/tasks.py.
"""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import settings


def now_utc() -> datetime:
    """Naive UTC, matching what `server_default=func.now()` writes."""
    return datetime.now(UTC).replace(tzinfo=None)


def today_local() -> date:
    """Today in the household's timezone, not the container's."""
    return datetime.now(ZoneInfo(settings.timezone)).date()
