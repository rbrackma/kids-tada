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
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import MemorySample, MemorySettings
from app.services.modules import REGISTRY

logger = logging.getLogger("uvicorn.error")

BACKEND = "kids-tada-backend"
NAS_AVAILABLE = "nas-available"
_SETTINGS_ID = "global"
DEFAULT_KEEP_DAYS = 90
# Never shorter than what the panel sums up; ten years is plenty.
MIN_KEEP_DAYS, MAX_KEEP_DAYS = 7, 3650
SUMMARY_DAYS = 7
CHART_DAYS = 90  # the small line of each container, however much is kept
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


def get_keep_days(db: Session) -> int:
    row = db.get(MemorySettings, _SETTINGS_ID)
    return row.keep_days if row is not None else DEFAULT_KEEP_DAYS


def set_keep_days(db: Session, days: int) -> None:
    """Older readings go at the next measurement."""
    db.merge(MemorySettings(id=_SETTINGS_ID, keep_days=days))
    db.commit()


def take_sample(db: Session, figures: dict[str, int], now: datetime | None = None) -> int:
    """Writes one row per figure and forgets what is older than the household keeps."""
    now = now or _now()
    db.add_all(MemorySample(taken_at=now, container=name, mib=mib) for name, mib in figures.items())
    db.query(MemorySample).filter(MemorySample.taken_at < now - timedelta(days=get_keep_days(db))).delete()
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
    # Highest reading of each local day, oldest first, CHART_DAYS days at most.
    daily_max: list[tuple[str, int]] = field(default_factory=list)


def summarise(db: Session, now: datetime | None = None) -> list[MemorySummary]:
    now = now or _now()
    zone = ZoneInfo(settings.timezone)
    # Admin asks every minute, so the database does the sums: the highest of each hour (UTC), from
    # which each local day follows. Only the last week is read line by line.
    hour = func.substr(MemorySample.taken_at, 1, 13)  # "2026-12-13 12": SQLite keeps a time as text
    hours = (
        db.query(MemorySample.container, hour, func.max(MemorySample.mib), func.max(MemorySample.taken_at))
        .filter(MemorySample.taken_at >= now - timedelta(days=min(CHART_DAYS, get_keep_days(db))))
        .group_by(hour, MemorySample.container)
        .order_by(hour)
        .all()
    )
    daily: dict[str, dict[str, int]] = {}
    last_at: dict[str, datetime] = {}
    local_day: dict[str, str] = {}
    for name, key, highest, last in hours:
        if key not in local_day:
            local_day[key] = datetime.fromisoformat(f"{key}:00+00:00").astimezone(zone).date().isoformat()
        days = daily.setdefault(name, {})
        days[local_day[key]] = max(days.get(local_day[key], 0), highest)
        last_at[name] = last

    week: dict[str, list[int]] = {}
    latest: dict[str, int] = {}
    recent_since = now - timedelta(seconds=max(settings.memory_sample_seconds, 60) * 3)
    readings = (
        db.query(MemorySample.container, MemorySample.taken_at, MemorySample.mib)
        .filter(MemorySample.taken_at >= now - timedelta(days=SUMMARY_DAYS))
        .order_by(MemorySample.taken_at)
    )
    for name, taken_at, mib in readings:
        week.setdefault(name, []).append(mib)
        if taken_at >= recent_since:
            latest[name] = mib
    return [
        MemorySummary(
            container=name,
            latest_mib=latest.get(name),
            latest_at=last_at[name],
            typical_mib=round(statistics.median(week[name])) if name in week else None,
            highest_mib=max(week[name]) if name in week else None,
            lowest_mib=min(week[name]) if name in week else None,
            daily_max=sorted(days.items()),
        )
        for name, days in sorted(daily.items())
    ]
