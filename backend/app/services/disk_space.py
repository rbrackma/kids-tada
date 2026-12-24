"""How much disk space Kids-TaDa takes, and how it grows, for Admin → Système → Données (ADR-0086).

Each container counts its own files (app/disk.py, `GET /disk`); the two web servers wrote theirs into
version.json as they started. The backend asks them all a few times a day and keeps one figure a day."""

import shutil
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.disk import disk
from app.models import DiskDay
from app.services.memory import BACKEND, DISK, get_keep_days, memory_urls
from app.services.modules import REGISTRY

NAS = "nas"
FREE, TOTAL, PROGRAM, FILES = "free", "total", "program", "files"
GIFS, EXPORTS = "gifs", "exports"  # any other item is a database file
# What a parent can do something about, counted apart from the rest of the main module's files.
FOLDERS = {GIFS: "data/gifs", EXPORTS: "data/exports"}
MEASURE_SECONDS = 6 * 3600
MAX_POINTS = 200
MIN_SPAN_DAYS = 7
DAY = 86400
# The first time, a module reads the size of every file it has, from a NAS's hard disk.
_TIMEOUT_SECONDS = 120.0

Figures = dict[tuple[str, str], int]


def _fetch(url: str) -> dict | None:
    try:
        response = httpx.get(url, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        answer = response.json()
        return answer if isinstance(answer, dict) else None
    except (httpx.HTTPError, ValueError):
        return None  # down, switched off, or an image from before /disk existed


def disk_urls() -> dict[str, str]:
    urls = {name: url.removesuffix("/memory") + "/disk" for name, url in memory_urls().items()}
    pages = {s.container: s.probe for s in REGISTRY if s.probe and s.probe.endswith("/version.json") and s.enabled() is not False}
    return urls | pages


def _items(answer: dict) -> dict[str, int]:
    """What one container answered, as item → bytes. Anything else in it is left out."""
    databases = answer.get("databases")
    found = {
        **(databases if isinstance(databases, dict) else {}),
        FILES: answer.get("files_bytes"),
        PROGRAM: answer.get("program_bytes"),
    }
    return {name: size for name, size in found.items() if isinstance(size, int) and (size > 0 or name != PROGRAM)}


def read_all(fetch: Callable[[str], dict | None] = _fetch) -> Figures:
    urls = disk_urls()
    with ThreadPoolExecutor(max_workers=4) as pool:
        answers = dict(zip(urls, pool.map(fetch, urls.values()), strict=True))
    ours = disk()
    apart = {item: disk(folder)["files_bytes"] for item, folder in FOLDERS.items()}
    answers[BACKEND] = {**ours, "files_bytes": max(0, ours["files_bytes"] - sum(apart.values()))}
    figures = {(name, item): size for name, answer in answers.items() if answer for item, size in _items(answer).items()}
    nas = shutil.disk_usage("data")  # the volume of the NAS that holds the databases
    figures |= {(BACKEND, item): size for item, size in apart.items()}
    return figures | {(NAS, FREE): nas.free, (NAS, TOTAL): nas.total}


def _today() -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


def write_down(db: Session, figures: Figures, today: date | None = None) -> None:
    """The last measurement of a day is the one that stays, for as long as the household keeps them."""
    today = today or _today()
    for (container, item), size in figures.items():
        db.merge(DiskDay(day=today, container=container, item=item, bytes=size))
    db.query(DiskDay).filter(DiskDay.day < today - timedelta(days=get_keep_days(db, DISK))).delete()
    db.commit()


@dataclass
class DiskLine:
    container: str
    item: str
    # Start of the day in seconds since 1970 → bytes, oldest first.
    points: list[tuple[int, int]]


@dataclass
class DiskHistory:
    start: int
    end: int
    step_seconds: int
    lines: list[DiskLine]


def history(db: Session, days: int, now: datetime | None = None) -> DiskHistory:
    """The last `days` days (0: all), but never an empty stretch before the first measurement: a chart of 90
    days with one week in its corner says nothing. MAX_POINTS each at most: the last figure of every step."""
    zone = ZoneInfo(settings.timezone)
    now = (now or datetime.now(UTC)).astimezone(zone)
    rows = db.query(DiskDay).order_by(DiskDay.day)
    if days:
        rows = rows.filter(DiskDay.day > now.date() - timedelta(days=days))
    kept = rows.all()
    first = min(kept[0].day if kept else now.date(), now.date() - timedelta(days=MIN_SPAN_DAYS))
    step = max(1, -(-((now.date() - first).days + 1) // MAX_POINTS))
    last_of_step: dict[tuple[str, str], dict[int, int]] = {}
    for row in kept:
        last_of_step.setdefault((row.container, row.item), {})[(row.day - first).days // step] = row.bytes

    def at(number: int) -> int:
        day = first + timedelta(days=number * step)
        return int(datetime(day.year, day.month, day.day, tzinfo=zone).timestamp())

    return DiskHistory(
        start=at(0), end=int(now.timestamp()), step_seconds=step * DAY,
        lines=[DiskLine(name, item, [(at(n), size) for n, size in steps.items()])
               for (name, item), steps in sorted(last_of_step.items())],
    )
