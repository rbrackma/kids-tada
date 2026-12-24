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
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import Integer, cast, func, insert, literal_column, select, union_all
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import MemoryHour, MemorySample, MemorySettings
from app.services.modules import REGISTRY

logger = logging.getLogger("uvicorn.error")

BACKEND = "kids-tada-backend"
NAS_AVAILABLE = "nas-available"
MEMORY, DISK = "global", "disk"  # the rows of memory_settings
DEFAULT_KEEP_DAYS = 90
# Never shorter than what the panel sums up; ten years is plenty.
MIN_KEEP_DAYS, MAX_KEEP_DAYS = 7, 3650
SUMMARY_DAYS = 7
DETAIL_DAYS = 90  # every reading; older ones become one line per hour
# A chart is given about this many points, whatever the period: 24 h in steps of 10 min, 7 days of 1 h,
# 30 days of 4 h, 90 days of 12 h.
MAX_POINTS = 200
_STEPS = [600, 3600, 4 * 3600, 12 * 3600, *(86400 * d for d in (1, 2, 4, 7, 14, 28))]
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


def nas_total_mib() -> int | None:
    kib = _read_kib("/proc/meminfo", "MemTotal")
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


def get_keep_days(db: Session, what: str = MEMORY) -> int:
    row = db.get(MemorySettings, what)
    return row.keep_days if row is not None else DEFAULT_KEEP_DAYS


def set_keep_days(db: Session, days: int, what: str = MEMORY) -> None:
    """Older readings go at the next measurement."""
    db.merge(MemorySettings(id=what, keep_days=days))
    db.commit()


def take_sample(db: Session, figures: dict[str, int], now: datetime | None = None) -> int:
    """Writes one row per figure, thins out the old ones and forgets what is older than the household keeps."""
    now = now or _now()
    db.add_all(MemorySample(taken_at=now, container=name, mib=mib) for name, mib in figures.items())
    oldest = now - timedelta(days=get_keep_days(db))
    db.query(MemorySample).filter(MemorySample.taken_at < oldest).delete()
    db.query(MemoryHour).filter(MemoryHour.hour < oldest).delete()
    _thin_out(db, now)
    db.commit()
    return len(figures)


def _thin_out(db: Session, now: datetime) -> None:
    """Readings older than DETAIL_DAYS become one row per hour. Whole hours only, so none is written twice."""
    before = (now - timedelta(days=DETAIL_DAYS)).replace(minute=0, second=0, microsecond=0)
    hour = func.substr(MemorySample.taken_at, 1, 13)  # "2026-12-13 12": SQLite keeps a time as text
    old = (
        db.query(MemorySample.container, hour, func.min(MemorySample.mib), func.avg(MemorySample.mib), func.max(MemorySample.mib))
        .filter(MemorySample.taken_at < before)
        .group_by(MemorySample.container, hour)
        .all()
    )
    if not old:
        return
    db.execute(insert(MemoryHour).prefix_with("OR REPLACE"), [
        {"container": name, "hour": datetime.fromisoformat(f"{key}:00"),
         "lowest_mib": lowest, "average_mib": round(average), "highest_mib": highest}
        for name, key, lowest, average, highest in old
    ])
    db.query(MemorySample).filter(MemorySample.taken_at < before).delete()


@dataclass
class MemorySummary:
    container: str
    # Last reading, if it's recent enough to still mean something.
    latest_mib: int | None
    latest_at: datetime
    # Over the last SUMMARY_DAYS days.
    typical_mib: int
    highest_mib: int
    lowest_mib: int


def summarise(db: Session, now: datetime | None = None) -> list[MemorySummary]:
    now = now or _now()
    week: dict[str, list[tuple[datetime, int]]] = {}
    readings = (
        db.query(MemorySample.container, MemorySample.taken_at, MemorySample.mib)
        .filter(MemorySample.taken_at >= now - timedelta(days=SUMMARY_DAYS))
        .order_by(MemorySample.taken_at)
    )
    for name, taken_at, mib in readings:
        week.setdefault(name, []).append((taken_at, mib))
    recent_since = now - timedelta(seconds=max(settings.memory_sample_seconds, 60) * 3)
    summaries = []
    for name, rows in sorted(week.items()):
        values = [mib for _, mib in rows]
        latest_at, latest = rows[-1]
        summaries.append(MemorySummary(
            container=name, latest_mib=latest if latest_at >= recent_since else None, latest_at=latest_at,
            typical_mib=round(statistics.median(values)), highest_mib=max(values), lowest_mib=min(values),
        ))
    return summaries


@dataclass
class MemoryHistory:
    # Seconds since 1970. The period asked for; with days=0, from the oldest figure on.
    start: int
    end: int
    # How much time one point stands for.
    step_seconds: int
    # container → (start of the step, lowest, average, highest), oldest first.
    points: dict[str, list[tuple[int, int, int, int]]]


def history(db: Session, days: int, now: datetime | None = None) -> MemoryHistory:
    """The figures of the last `days` days (0: all of them), in MAX_POINTS steps at most."""
    now = now or _now()
    end = int(now.replace(tzinfo=UTC).timestamp())
    if days:
        since = now - timedelta(days=days)
    else:
        kept = [t for t in (db.query(func.min(MemorySample.taken_at)).scalar(), db.query(func.min(MemoryHour.hour)).scalar()) if t]
        since = min(kept, default=now)
    start = int(since.replace(tzinfo=UTC).timestamp())
    step = max(settings.memory_sample_seconds, next((s for s in _STEPS if (end - start) / s <= MAX_POINTS), _STEPS[-1]))
    # Steps begin at the household's midnight, not at UTC's.
    offset = datetime.fromtimestamp(end, ZoneInfo(settings.timezone)).utcoffset()
    shift = int(offset.total_seconds()) if offset else 0

    def steps(at, lowest, average, highest):
        # strftime: a column of its own kind of time becomes seconds, inside the database
        number = ((cast(func.strftime("%s", at), Integer) + shift) / literal_column(str(step))).label("step")
        return select(at.class_.container.label("container"), cast(number, Integer).label("step"),
                      lowest.label("lowest"), average.label("average"), highest.label("highest")).where(at >= since)

    both = union_all(
        steps(MemorySample.taken_at, MemorySample.mib, MemorySample.mib, MemorySample.mib),
        steps(MemoryHour.hour, MemoryHour.lowest_mib, MemoryHour.average_mib, MemoryHour.highest_mib),
    ).subquery()
    rows = db.execute(
        select(both.c.container, both.c.step, func.min(both.c.lowest), func.avg(both.c.average), func.max(both.c.highest))
        .group_by(both.c.container, both.c.step)
        .order_by(both.c.container, both.c.step)
    )
    points: dict[str, list[tuple[int, int, int, int]]] = {}
    for name, number, lowest, average, highest in rows:
        points.setdefault(name, []).append((number * step - shift, lowest, round(average), highest))
    return MemoryHistory(start=start, end=end, step_seconds=step, points=points)
