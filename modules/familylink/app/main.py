"""Family Link provider module (ADR-0046 step 3).

Runs as its own container so the Google cookie never has to live in the
kiosk backend ("the backend never holds the Google cookies. Only this
module does" -- ADR-0046), and so a Google-side breakage degrades automatic
screen-time grants only, never the kiosk's tasks and coins. Mirrors the
Pronote module's shape (app/api, app/services, app/db, app/core).
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.app_limits import router as app_limits_router
from app.api.deps import get_reader
from app.api.grants import router as grants_router
from app.api.schedule import router as schedule_router
from app.core.config import settings
from app.db.session import SessionLocal, init_db
from app.disk import disk
from app.services import child_links, cookie_journal
from app.services.cookie_keeper import age_text, pasted_at, rotate
from app.services.familylink_client import (
    FamilyLinkAuthError,
    FamilyLinkClient,
    FamilyLinkError,
)
from app.services.pause import pause
from app.services.secret_file import encrypt_existing

logger = logging.getLogger("uvicorn.error")

scheduler = AsyncIOScheduler()


def _restore_job() -> None:
    from app.db.session import SessionLocal
    from app.services.grants import restore_due_grants

    db = SessionLocal()
    try:
        client = FamilyLinkClient(Path(settings.familylink_module_cookie_file))
        restore_due_grants(db, client)
    except Exception:
        logger.exception("Restore check failed")
    finally:
        db.close()


def _cookie_health_transition(previous: bool | None, current: bool) -> str | None:
    """The log line for this valid/invalid transition, or `None` if nothing changed --
    kept separate from the job below so the wording is testable without a real client."""
    if current == previous:
        return None
    if current:
        return "Family Link cookie is valid again."
    return "Family Link cookie just stopped working -- paste a fresh one via POST /admin/cookie."


def _cookie_rotate_job() -> None:
    """Refreshes the Google session the way a browser does (ADR-0052), so the pasted
    cookie doesn't go stale. Logs the outcome with the cookie's age: the container's logs
    then show how long a paste really lasts."""
    cookie_file = Path(settings.familylink_module_cookie_file)
    try:
        result = rotate(cookie_file)
    except Exception:
        logger.exception("Cookie rotation failed")
        return
    _journal(lambda db: cookie_journal.rotation(db, result.outcome, result.renewed))
    age = age_text(cookie_file)
    if result.outcome == "rotated" and not any(n.endswith("PSIDTS") for n in result.renewed):
        # Not a real refresh: the session still ends when its __Secure-1PSIDTS runs out.
        logger.info("Google answered the refresh without a new __Secure-1PSIDTS (%s)%s", ", ".join(result.renewed), age)
    elif result.outcome == "rotated":
        logger.info("Google session refreshed (%s)%s", ", ".join(result.renewed), age)
    elif result.outcome == "unchanged":
        logger.info("Google session checked, nothing to refresh yet%s", age)
    elif result.outcome == "refused":
        logger.warning("Google refused to refresh the session%s -- it has ended; paste a fresh cookie.", age)


_last_cookie_valid: bool | None = None


def _journal(write) -> None:
    """Runs one session-journal write with its own database session; never raises."""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        write(db)
    except Exception:
        logger.exception("Cookie journal: write failed")
    finally:
        db.close()


def _cookie_health_job() -> None:
    """Runs on the same timer as the restore check (ADR-0046 follow-up). Logs only the
    moment the cookie's validity changes, so the container's own logs become a free,
    timestamped answer to "how long did this cookie actually survive" (ADR-0046's open
    question 4) -- no Admin tab needs to be open, and no external monitoring is needed."""
    global _last_cookie_valid
    cookie_file = Path(settings.familylink_module_cookie_file)
    if not cookie_file.exists():
        return
    try:
        client = FamilyLinkClient(cookie_file)
        try:
            client.health_check()
            current = True
        except FamilyLinkAuthError as exc:
            current = False
            refused = str(exc)
            _journal(lambda db: cookie_journal.checked(db, False, refused))
        except FamilyLinkError as exc:
            error = str(exc)
            _journal(lambda db: cookie_journal.checked(db, None, error))
            return  # some other transient failure, not a verdict on the cookie itself
        if current:
            _journal(lambda db: cookie_journal.checked(db, True))
        message = _cookie_health_transition(_last_cookie_valid, current)
        if message:
            (logger.info if current else logger.warning)(message + age_text(cookie_file))
        _last_cookie_valid = current
    except Exception:
        logger.exception("Cookie health check failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        child_links.apply(db)
    cookie_file = Path(settings.familylink_module_cookie_file)
    encrypt_existing(cookie_file)
    # A cookie already there with no open session: follow its life from now on.
    _journal(lambda db: cookie_journal.ensure_started(db, cookie_file, pasted_at(cookie_file)))
    if settings.children:
        logger.info("Family Link module: %d child(ren) linked", len(settings.children))
    else:
        logger.warning("No child is linked to a Family Link account yet: Admin → Family → Screen time.")

    scheduler.add_job(
        _restore_job,
        IntervalTrigger(seconds=settings.familylink_restore_check_seconds),
        id="familylink-restore",
        # Also tried shortly after boot -- "a reboot never leaves an app
        # unlimited" (ADR-0046) -- but not during startup itself.
        next_run_time=datetime.now(ZoneInfo(settings.familylink_timezone)) + timedelta(seconds=10),
    )
    scheduler.add_job(
        _cookie_health_job,
        IntervalTrigger(seconds=settings.familylink_cookie_check_seconds),
        id="familylink-cookie-health",
        next_run_time=datetime.now(ZoneInfo(settings.familylink_timezone)) + timedelta(seconds=10),
    )
    if settings.familylink_cookie_rotate_seconds > 0:
        scheduler.add_job(
            _cookie_rotate_job,
            IntervalTrigger(seconds=settings.familylink_cookie_rotate_seconds),
            id="familylink-cookie-rotate",
            next_run_time=datetime.now(ZoneInfo(settings.familylink_timezone)) + timedelta(seconds=20),
        )
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="kids-tada-familylink", version="0.1.0", lifespan=lifespan)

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
app.include_router(schedule_router)
app.include_router(app_limits_router)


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
def health(client: FamilyLinkClient = Depends(get_reader)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """Reachability for the generic status probe (ADR-0043), plus
    `cookie_valid` for the richer "sign-in expired" message
    (backend/app/services/modules.py reads this key)."""
    cookie_valid: bool | None = None
    if Path(settings.familylink_module_cookie_file).exists():
        try:
            client.health_check()
            cookie_valid = True
        except FamilyLinkAuthError:
            cookie_valid = False
        except FamilyLinkError:
            cookie_valid = False
    return {
        "status": "ok",
        "memory_mib": _memory_mib(),
        "provider": "familylink",
        "children": len(settings.children),
        "child_ids": [c.id for c in settings.children],
        "cookie_valid": cookie_valid,
    }
