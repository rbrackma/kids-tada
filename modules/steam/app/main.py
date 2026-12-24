"""Steam provider module (ADR-0048).

Runs as its own container so the Steam sign-in never has to live in the kiosk
backend, and so a Steam-side breakage degrades automatic screen-time grants
only, never the kiosk's tasks and coins -- the same reasons as the Family
Link module (ADR-0046), whose shape this mirrors.
"""

import logging
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.admin import sign_in_days_left
from app.api.deps import get_client, get_reader, read_pin
from app.api.grants import router as grants_router
from app.api.playtime import router as playtime_router
from app.core.config import settings
from app.db.session import SessionLocal, init_db
from app.disk import disk
from app.services import child_links
from app.services.pause import pause
from app.services.secret_file import encrypt_existing
from app.services.steam_client import SteamAuthError, SteamClient, SteamError

logger = logging.getLogger("uvicorn.error")

scheduler = AsyncIOScheduler()


def _token_health_transition(previous: bool | None, current: bool) -> str | None:
    """The log line for this valid/invalid transition, or None if nothing changed."""
    if current == previous:
        return None
    if current:
        return "Steam sign-in is valid again."
    return "Steam sign-in just stopped working -- sign in again at /admin/login."


_last_token_valid: bool | None = None


def _restore_job() -> None:
    from app.db.session import SessionLocal
    from app.services.grants import restore_due_grants

    db = SessionLocal()
    try:
        restore_due_grants(db, get_client(), pin=read_pin())
    except Exception:
        logger.exception("Steam restore check failed")
    finally:
        db.close()


def _baseline_job() -> None:
    """Saves each child's Steam running total the first time a day is seen, so minutes played
    per day are known even on days nobody opens Admin (ADR-0064)."""
    from app.db.session import SessionLocal
    from app.services.baselines import record_baselines
    from app.services.games import ensure_game_baselines

    if not settings.children or not Path(settings.steam_module_credentials_file).exists():
        return
    db = SessionLocal()
    try:
        from app.models import DailyBaseline

        day = datetime.now(UTC).astimezone(ZoneInfo(settings.steam_timezone)).date().isoformat()
        if all(db.get(DailyBaseline, (c.id, day)) is not None for c in settings.children):
            return  # today already started for everyone: no call to Steam
        games = get_client().get_playtime_games()
        record_baselines(db, {steamid: sum(g.values()) for steamid, g in games.items()}, day)
        for child in settings.children:
            if child.steamid in games:
                ensure_game_baselines(db, child.id, date.fromisoformat(day), games[child.steamid])
    except SteamError:
        logger.info("Steam play time totals not available right now; trying again later")
    except Exception:
        logger.exception("Saving Steam daily baselines failed")
    finally:
        db.close()


def _token_health_job() -> None:
    """Logs only the moment the sign-in's validity changes, so the container's
    logs answer "how long did the sign-in really last" (ADR-0048 spike Q4)."""
    global _last_token_valid
    credentials = Path(settings.steam_module_credentials_file)
    if not credentials.exists():
        return
    try:
        try:
            SteamClient(credentials).health_check()
            current = True
        except SteamAuthError:
            current = False
        except SteamError:
            return  # transient, not a verdict on the token
        message = _token_health_transition(_last_token_valid, current)
        if message:
            (logger.info if current else logger.warning)(message)
        _last_token_valid = current
    except Exception:
        logger.exception("Steam token health check failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        child_links.apply(db)
    encrypt_existing(Path(settings.steam_module_credentials_file), Path(settings.steam_module_pin_file))
    if settings.children:
        logger.info("Steam module: %d child(ren) linked", len(settings.children))
    else:
        logger.warning("No child is linked to a Steam account yet: Admin → Family → Screen time.")
    scheduler.add_job(
        _token_health_job,
        IntervalTrigger(seconds=settings.steam_health_check_seconds),
        id="steam-token-health",
        next_run_time=datetime.now(UTC) + timedelta(seconds=10),
    )
    # Only "weekly" grants need putting back; harmless otherwise. Also shortly after
    # boot, so a crash between grant and midnight never leaves a day raised.
    scheduler.add_job(
        _restore_job,
        IntervalTrigger(seconds=settings.steam_restore_check_seconds),
        id="steam-restore",
        next_run_time=datetime.now(UTC) + timedelta(seconds=15),
    )
    scheduler.add_job(
        _baseline_job,
        IntervalTrigger(seconds=settings.steam_baseline_check_seconds),
        id="steam-daily-baselines",
        next_run_time=datetime.now(UTC) + timedelta(seconds=20),
    )
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="kids-tada-steam", version="0.1.0", lifespan=lifespan)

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
        # A refused request (4xx) changed nothing: it must not end the pause. Nor must polling the
        # QR code, which forgets by itself once the code was scanned.
        changed = request.method not in ("GET", "HEAD", "OPTIONS") and not 400 <= status < 500
        if changed and request.url.path != "/admin/login/poll":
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
def health(client: SteamClient = Depends(get_reader)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """Reachability for the generic status probe (ADR-0043), plus `sign_in_valid`
    and `sign_in_days_left`, which backend/app/services/modules.py turns into a
    warning in Admin's module panel."""
    sign_in_valid: bool | None = None
    if Path(settings.steam_module_credentials_file).exists():
        try:
            client.health_check()
            sign_in_valid = True
        except SteamError:
            sign_in_valid = False
    return {
        "status": "ok",
        "memory_mib": _memory_mib(),
        "provider": "steam",
        "children": len(settings.children),
        "sign_in_valid": sign_in_valid,
        "sign_in_days_left": sign_in_days_left(client),
    }
