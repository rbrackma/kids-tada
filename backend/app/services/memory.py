"""How much memory each container uses, written down every few minutes (ADR-0054).

Measure only, for now: the figures show in Admin's module panel, with their history, so
that warning limits can later be set from what this NAS really does — not from a guess.

Every container reads its own figure from inside (/proc/self/status, no Docker access):
the backend directly, the modules through their `GET /memory`. The NAS's available memory
comes from /proc/meminfo, which inside a container still describes the whole NAS.
"""

import logging
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import MemorySample
from app.services.modules import REGISTRY

logger = logging.getLogger("uvicorn.error")

BACKEND = "kids-tada-backend"
NAS_AVAILABLE = "nas-available"
KEEP_DAYS = 30
SUMMARY_DAYS = 7
_TIMEOUT_SECONDS = 3.0


def _read_kib(path: str, key: str) -> int | None:
    """The `key:  1234 kB` line of a /proc file, in KiB. None off Linux or if it's missing."""
    try:
        for line in Path(path).read_text().splitlines():
            if line.startswith(f"{key}:"):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return None


def own_memory_mib() -> int | None:
    kib = _read_kib("/proc/self/status", "VmRSS")
    return None if kib is None else kib // 1024


def nas_available_mib() -> int | None:
    kib = _read_kib("/proc/meminfo", "MemAvailable")
    return None if kib is None else kib // 1024


def memory_urls() -> dict[str, str]:
    """Each module that answers /health, and is not switched off, has a /memory next to it."""
    return {
        spec.container: spec.probe.removesuffix("/health") + "/memory"
        for spec in REGISTRY
        if spec.probe and spec.probe.endswith("/health") and spec.enabled() is not False
    }


def _fetch(url: str) -> int | None:
    try:
        response = httpx.get(url, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        value = response.json().get("memory_mib")
        return value if isinstance(value, int) else None
    except (httpx.HTTPError, ValueError, AttributeError):
        return None  # down, switched off, or an image from before /memory existed


def read_all(fetch: Callable[[str], int | None] = _fetch) -> dict[str, int]:
    figures = {BACKEND: own_memory_mib(), NAS_AVAILABLE: nas_available_mib()}
    figures.update({name: fetch(url) for name, url in memory_urls().items()})
    return {name: mib for name, mib in figures.items() if mib is not None}


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def take_sample(db: Session, figures: dict[str, int], now: datetime | None = None) -> int:
    """Writes one row per figure and forgets anything older than KEEP_DAYS."""
    now = now or _now()
    db.add_all(MemorySample(taken_at=now, container=name, mib=mib) for name, mib in figures.items())
    db.query(MemorySample).filter(MemorySample.taken_at < now - timedelta(days=KEEP_DAYS)).delete()
    db.commit()
    return len(figures)


@dataclass
class MemorySummary:
    container: str
    # Last reading, if it's recent enough to still mean something.
    latest_mib: int | None
    latest_at: datetime | None
    # Over the last SUMMARY_DAYS days.
    typical_mib: int | None
    highest_mib: int | None
    lowest_mib: int | None
    # Highest reading of each local day, oldest first, KEEP_DAYS days at most.
    daily_max: list[tuple[str, int]] = field(default_factory=list)


def summarise(db: Session, now: datetime | None = None) -> list[MemorySummary]:
    now = now or _now()
    zone = ZoneInfo(settings.timezone)
    rows = (
        db.query(MemorySample)
        .filter(MemorySample.taken_at >= now - timedelta(days=KEEP_DAYS))
        .order_by(MemorySample.taken_at)
        .all()
    )
    by_container: dict[str, list[MemorySample]] = {}
    for row in rows:
        by_container.setdefault(row.container, []).append(row)

    recent_since = now - timedelta(seconds=max(settings.memory_sample_seconds, 60) * 3)
    week_since = now - timedelta(days=SUMMARY_DAYS)
    summaries = []
    for name, samples in sorted(by_container.items()):
        week = [s.mib for s in samples if s.taken_at >= week_since]
        last = samples[-1]
        daily: dict[str, int] = {}
        for s in samples:
            day = s.taken_at.replace(tzinfo=UTC).astimezone(zone).date().isoformat()
            daily[day] = max(daily.get(day, 0), s.mib)
        summaries.append(MemorySummary(
            container=name,
            latest_mib=last.mib if last.taken_at >= recent_since else None,
            latest_at=last.taken_at,
            typical_mib=round(statistics.median(week)) if week else None,
            highest_mib=max(week) if week else None,
            lowest_mib=min(week) if week else None,
            daily_max=sorted(daily.items()),
        ))
    return summaries
