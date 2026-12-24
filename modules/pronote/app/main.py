"""Pronote homework-provider module.

Runs as its own service so that a French-specific ENT/SAML dependency (and any
breakage or downtime in it) can never take the kiosk down, and so that another
country's homework system can be dropped in as a sibling container speaking the
same provider contract — see app/api/homework.py.
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.api.admin import router as admin_router
from app.api.grades import router as grades_router
from app.api.homework import router as homework_router
from app.api.logins import router as logins_router
from app.api.timetable import router as timetable_router
from app.core.config import settings
from app.db.session import SessionLocal, get_db, init_db
from app.disk import disk
from app.services import logins

logger = logging.getLogger("uvicorn.error")

scheduler = AsyncIOScheduler()


def _sync_job() -> None:
    from app.services.sync import sync_all

    db = SessionLocal()
    try:
        sync_all(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        count = len(logins.children(db))
    logger.info("Pronote module: %d child(ren) connected (Admin → École)", count)

    scheduler.add_job(
        _sync_job,
        IntervalTrigger(seconds=settings.pronote_sync_interval_seconds),
        id="pronote-sync",
        # First run shortly after boot rather than a full interval later, but
        # not during startup itself — an ENT login takes seconds and would
        # hold the health check down. (Passing None here would *pause* the
        # job, which is APScheduler's way of adding a job that never fires.)
        next_run_time=datetime.now(ZoneInfo(settings.timezone)) + timedelta(seconds=10),
    )
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="kids-tada-pronote", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://[^/]+:(12345|9999)$",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(homework_router)
app.include_router(timetable_router)
app.include_router(grades_router)
app.include_router(admin_router)
app.include_router(logins_router)


def _memory_mib() -> int | None:
    """This container's own memory in MiB, read from inside (/proc/self/status, no Docker
    access). The backend writes it down every few minutes (ADR-0054). None off Linux."""
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


@app.get("/memory")
def memory() -> dict:
    """Cheap, unlike /health (no outside call): what the backend polls (ADR-0054)."""
    return {"memory_mib": _memory_mib()}


@app.get("/disk")
def disk_space() -> dict:
    """What this container takes on the disk; the backend asks a few times a day (ADR-0086)."""
    return disk()


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return {
        "status": "ok",
        "memory_mib": _memory_mib(),
        "provider": "pronote",
        "children": len(logins.children(db)),
        # Kept, but can no longer be opened: to be typed in again (Admin's module panel says so).
        "broken_logins": sum(login["state"] == "broken" for login in logins.describe(db)),
    }
