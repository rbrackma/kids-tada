"""Microsoft Family Safety provider module (ADR-0066).

Runs as its own container so the Microsoft sign-in never has to live in the kiosk
backend, and so a breakage on Microsoft's side degrades automatic screen-time grants
only, never the kiosk's tasks and coins -- the same reasons, and the same shape, as
the Family Link and Steam modules.
"""

import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.admin import sign_in_state
from app.api.deps import credentials_path, get_client, get_reader
from app.api.grants import router as grants_router
from app.api.playtime import router as playtime_router
from app.core.config import settings
from app.db.session import SessionLocal, init_db
from app.disk import disk
from app.services import child_links
from app.services.familysafety_client import FamilySafetyClient
from app.services.pause import pause
from app.services.secret_file import encrypt_existing

logger = logging.getLogger("uvicorn.error")

scheduler = AsyncIOScheduler()


def _restore_job() -> None:
    from app.db.session import SessionLocal
    from app.services.grants import restore_due_days

    db = SessionLocal()
    try:
        restore_due_days(db, get_client())
    except Exception:
        logger.exception("Putting raised days back failed")
    finally:
        db.close()


def _sign_in_transition(previous: bool | None, current: bool) -> str | None:
    """The log line for this valid/invalid transition, or None if nothing changed."""
    if current == previous:
        return None
    if current:
        return "Microsoft sign-in is valid."
    return "Microsoft sign-in just stopped working -- sign in again at /admin/login."


_last_valid: bool | None = None


def _sign_in_job() -> None:
    """Logs only the moment the sign-in's validity changes, so the logs answer "how long
    does it last" (ADR-0066, question 2). Also keeps the sign-in used, and so renewed."""
    global _last_valid
    if not credentials_path().exists():
        return
    try:
        _, valid, _ = sign_in_state(get_client())
        if valid is None:
            return  # Microsoft's trouble, not a verdict
        message = _sign_in_transition(_last_valid, valid)
        if message:
            (logger.info if valid else logger.warning)(message)
        _last_valid = valid
    except Exception:
        logger.exception("Microsoft sign-in check failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        child_links.apply(db)
    encrypt_existing(Path(settings.familysafety_module_credentials_file))
    if settings.children:
        logger.info("Family Safety module: %d child(ren) linked", len(settings.children))
    else:
        logger.warning("No child is linked to a Family Safety account yet: Admin → Family → Screen time.")
    scheduler.add_job(
        _sign_in_job, IntervalTrigger(seconds=settings.familysafety_health_check_seconds),
        id="familysafety-sign-in", next_run_time=datetime.now(UTC) + timedelta(seconds=10),
    )
    # Also shortly after boot, so a NAS off at midnight never leaves a day raised.
    scheduler.add_job(
        _restore_job, IntervalTrigger(seconds=settings.familysafety_restore_check_seconds),
        id="familysafety-restore", next_run_time=datetime.now(UTC) + timedelta(seconds=15),
    )
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="kids-tada-familysafety", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://[^/]+:(12345|9999)$",
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def fresh_after_a_change(request: Request, call_next):
    """A grant, a sign-in or a saved limit: the next one who asks sees it (ADR-0081)."""
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # A refused request (4xx) changed nothing: it must not end the pause.
        if request.method not in ("GET", "HEAD", "OPTIONS") and not 400 <= status < 500:
            pause.forget()


app.include_router(grants_router)
app.include_router(admin_router)
app.include_router(playtime_router)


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
def health(client: FamilySafetyClient = Depends(get_reader)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """Reachability for the generic status probe (ADR-0043), plus the sign-in's state,
    which backend/app/services/modules.py turns into a warning in Admin's module panel."""
    signed_in, valid, _ = sign_in_state(client)
    return {
        "status": "ok",
        "memory_mib": _memory_mib(),
        "provider": "family_safety",
        "children": len(settings.children),
        "child_ids": [c.id for c in settings.children],
        "signed_in": signed_in,
        "sign_in_valid": valid,
    }
