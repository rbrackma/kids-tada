import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.admin_code import require_code
from app.api.admin_code import router as admin_code_router
from app.api.bonuses import router as bonuses_router
from app.api.child_links import router as child_links_router
from app.api.coins import router as coins_router
from app.api.countdowns import router as countdowns_router
from app.api.debug import router as debug_router
from app.api.disk import router as disk_router
from app.api.documents import router as documents_router
from app.api.extra_time import router as extra_time_router
from app.api.familylink import router as familylink_router
from app.api.familysafety import router as familysafety_router
from app.api.gifs import router as gifs_router
from app.api.grades import router as grades_router
from app.api.homework import router as homework_router
from app.api.household import router as household_router
from app.api.kiosk_playtime import router as kiosk_playtime_router
from app.api.language import router as language_router
from app.api.memory import router as memory_router
from app.api.module_gate import router as module_gate_router
from app.api.modules import router as modules_router
from app.api.offline_export import router as offline_export_router
from app.api.reward_unit import router as reward_unit_router
from app.api.rewards import router as rewards_router
from app.api.schema import kiosk_router as kiosk_database_router
from app.api.schema import router as schema_router
from app.api.screen_time import router as screen_time_router
from app.api.setup import router as setup_router
from app.api.stats import router as stats_router
from app.api.steam import router as steam_router
from app.api.task_lists import router as task_lists_router
from app.api.tasks import router as tasks_router
from app.api.timetable import router as timetable_router
from app.api.usage import router as usage_router
from app.api.year_review_card import router as year_review_card_router
from app.core.config import ChildConfig, settings
from app.core.error_codes import HEADER, coded
from app.core.version import GIT_SHA, STARTED_AT, VERSION
from app.db.session import SessionLocal, get_db, init_db
from app.services import household
from app.services.countdowns import sweep_expired_countdowns
from app.services.disk_space import MEASURE_SECONDS
from app.services.gifs import DAILY_DOWNLOAD_HOUR, GIF_APPROVED_ROOT, run_daily_gif_download
from app.services.google_token import encrypt_tokens_in_secrets
from app.services.screens import ScreenAddress, Seen, seen
from app.services.usage import READ_EVERY_MINUTES

logger = logging.getLogger("uvicorn.error")

scheduler = AsyncIOScheduler()


def _run_daily_gif_download_job() -> None:
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        run_daily_gif_download(db)
    finally:
        db.close()


def _sweep_expired_countdowns_job() -> None:
    """Applies a countdown's coin penalty the moment its window (duration +
    grace) elapses with no acknowledgement — independent of any kiosk still
    being online to report it (see services/countdowns.py)."""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        sweep_expired_countdowns(db)
    finally:
        db.close()


def _task_day_counts_job() -> None:
    """Just before midnight: every child's list counts for the day (ADR-0064), even if no
    kiosk looked at their tasks since the last change."""
    from app.db.session import SessionLocal
    from app.services.stats_records import record_all_task_day_counts

    db = SessionLocal()
    try:
        record_all_task_day_counts(db)
    finally:
        db.close()


def _steam_play_time_job() -> None:
    """Copies minutes played per day from the Steam module (ADR-0064); off without it."""
    from zoneinfo import ZoneInfo

    from app.db.session import SessionLocal
    from app.services.stats_records import sync_steam_play_time

    db = SessionLocal()
    try:
        sync_steam_play_time(db, datetime.now(ZoneInfo(settings.timezone)).date())
    except Exception:
        logger.exception("Copying Steam play time failed (ADR-0064)")
    finally:
        db.close()


def _usage_job() -> None:
    """What each child used the screens for since the last look (ADR-0088)."""
    from app.db.session import SessionLocal
    from app.services.usage import read_all

    with SessionLocal() as db:
        read_all(db)


def _disk_job() -> None:
    """Writes down the disk space each container and database takes (ADR-0086)."""
    from app.db.session import SessionLocal
    from app.services.disk_space import read_all, write_down

    figures = read_all()
    with SessionLocal() as db:
        write_down(db, figures)


def _memory_sample_job() -> None:
    """Writes down each container's memory and the NAS's available memory (ADR-0054)."""
    from app.db.session import SessionLocal
    from app.services.memory import read_all, take_sample

    figures = read_all()
    db = SessionLocal()
    try:
        take_sample(db, figures)
    finally:
        db.close()


def log_google_tasks_startup_status(children: list[ChildConfig]) -> None:
    if not children or any(c.is_demo for c in children):
        logger.warning("No child yet: add the first one in Admin → System → Children.")
        return

    logger.info("Checking Google Tasks API access for %d configured child(ren)", len(children))
    for child in children:
        if child.token_file and not child.task_list_prefix:
            logger.warning("%s reads Google Tasks without the start of its lists' names: "
                           "Admin → System → Children.", child.id)

    from app.services.gtasks_sync import validate_google_tasks_access

    # A child without a token file has built-in lists only (ADR-0063): nothing to check.
    for token_file in {child.token_file for child in children if child.token_file}:
        validate_google_tasks_access(token_file)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    encrypt_tokens_in_secrets()
    with SessionLocal() as db:
        household.start(db)
    log_google_tasks_startup_status(settings.children)
    # There is no background sync job: every /children/{id}/tasks request reads Google Tasks
    # live (app/services/task_provider.py, ADR-0044) — a periodic poll was once planned here
    # but never built, and nothing depends on it existing.
    scheduler.add_job(
        _run_daily_gif_download_job,
        CronTrigger(hour=DAILY_DOWNLOAD_HOUR, minute=0, timezone=settings.timezone),
        id="daily-gif-download",
    )
    scheduler.add_job(
        _sweep_expired_countdowns_job,
        IntervalTrigger(seconds=5),
        id="sweep-expired-countdowns",
    )
    # Records for the family stats (ADR-0064, step 1).
    scheduler.add_job(
        _task_day_counts_job,
        CronTrigger(hour=23, minute=55, timezone=settings.timezone),
        id="task-day-counts",
    )
    if settings.steam_provider_url:
        scheduler.add_job(
            _steam_play_time_job,
            IntervalTrigger(hours=1),
            id="steam-play-time",
            next_run_time=datetime.now(UTC) + timedelta(seconds=90),
        )
    if settings.familylink_provider_url or settings.familysafety_provider_url or settings.steam_provider_url:
        # On the clock's quarters, so a reading just after midnight closes the day.
        scheduler.add_job(
            _usage_job,
            CronTrigger(minute=f"*/{READ_EVERY_MINUTES}", second=20, timezone=settings.timezone),
            id="screen-usage",
            next_run_time=datetime.now(UTC) + timedelta(seconds=120),
        )
    if settings.memory_sample_seconds > 0:
        scheduler.add_job(
            _memory_sample_job,
            IntervalTrigger(seconds=settings.memory_sample_seconds),
            id="memory-sample",
            next_run_time=datetime.now(UTC) + timedelta(seconds=60),
        )
        scheduler.add_job(
            _disk_job, IntervalTrigger(seconds=MEASURE_SECONDS), id="disk-space",
            next_run_time=datetime.now(UTC) + timedelta(seconds=150),  # the modules have started too
        )
    scheduler.start()
    yield
    scheduler.shutdown()


# With a code set, everything but what the kiosk needs asks for it (ADR-0049).
app = FastAPI(title="kids-tada", version=VERSION, lifespan=lifespan, dependencies=[Depends(require_code)])


async def _unhandled_exception_response(request: Request, exc: Exception) -> JSONResponse:
    """The body of `_catch_unhandled_exceptions` below, factored out so it's unit-testable
    without going through a real ASGI call. See that middleware's own docstring for why
    this has to be a middleware and not `@app.exception_handler(Exception)`.

    The single most common cause of an unhandled exception here, in practice: a feature
    shipped with a new DB column (ADR-0025's additive schema repair) and the one-click
    apply in Admin's own database section hasn't been clicked since deploying it. Detect
    exactly that and say so, instead of a bare "internal server error."
    """
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    detail, headers = "Internal server error.", None
    if isinstance(exc, OperationalError) and "no such column" in str(exc).lower():
        from app.services.schema import inspect_schema

        try:
            addable, _ = inspect_schema()
        except Exception:  # noqa: BLE001 - this is already inside error handling; never let the hint crash it
            addable = []
        if addable:
            headers = coded("database_update")
            detail = (
                "Internal server error: the database is missing a column this code "
                "expects. Open Admin's \U0001F5C4 Base de données section and apply "
                "the pending schema update, then try again."
            )
    # The kind of error only, never its text, which may quote the family's data. The log has it all.
    return JSONResponse(status_code=500, content={"detail": detail, "error": type(exc).__name__}, headers=headers)


@app.middleware("http")
async def _catch_unhandled_exceptions(request: Request, call_next):
    """`@app.exception_handler(Exception)` (tried first) never gets CORS headers attached
    to its response -- Starlette special-cases a handler registered for the literal
    `Exception` class into `ServerErrorMiddleware`, which sits *outside* every
    `add_middleware()` call including `CORSMiddleware` below. A browser then sees only an
    opaque "Failed to fetch" with no readable error at all, hiding whatever actually went
    wrong. Registering as `@app.middleware("http")` *before* `app.add_middleware(CORSMiddleware,
    ...)` instead places it *inside* CORSMiddleware (confirmed via `app.build_middleware_stack()`
    -- middleware wrap in last-added-is-outermost order), so the response it returns keeps
    its CORS headers and the frontend's own error handling (which already reads `detail`
    off a JSON body) gets something to show."""
    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001 - this *is* the app's catch-all for an unhandled exception
        return await _unhandled_exception_response(request, exc)


app.add_middleware(
    CORSMiddleware,
    # Host-agnostic on purpose: a LAN client hits the Screen/Admin apps by the NAS's
    # own IP or hostname, never "localhost" — only the two frontend ports are fixed.
    allow_origin_regex=r"^https?://[^/]+:(12345|9999)$",
    # Both apps now come through their own address (ADR-0084), so this only serves a page opened before
    # that update, until it reloads. Another website can't use the cookie: it is SameSite=Strict.
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", HEADER],
)

app.add_middleware(ScreenAddress)

app.include_router(admin_code_router)
app.include_router(tasks_router)
app.include_router(task_lists_router)
app.include_router(bonuses_router)
app.include_router(coins_router)
app.include_router(child_links_router)
app.include_router(countdowns_router)
app.include_router(debug_router)
app.include_router(documents_router)
app.include_router(extra_time_router)
app.include_router(familylink_router)
app.include_router(familysafety_router)
app.include_router(gifs_router)
app.include_router(grades_router)
app.include_router(homework_router)
app.include_router(kiosk_playtime_router)
app.include_router(household_router)
app.include_router(language_router)
app.include_router(modules_router)
app.include_router(module_gate_router)
app.include_router(memory_router)
app.include_router(disk_router)
app.include_router(offline_export_router)
app.include_router(reward_unit_router)
app.include_router(rewards_router)
app.include_router(schema_router)
app.include_router(setup_router)
app.include_router(kiosk_database_router)
app.include_router(screen_time_router)
app.include_router(stats_router)
app.include_router(usage_router)
app.include_router(steam_router)
app.include_router(timetable_router)
app.include_router(year_review_card_router)

# Approved celebration GIFs — served to the kiosk (and used as thumbnail
# sources in the Admin "kept GIFs" re-review section). Pending candidates are
# NOT exposed here; those go through GET /gifs/pending/{id}/file instead so
# an undecided GIF is never linkable/servable outside the review flow.
app.mount("/gif-files", StaticFiles(directory=str(GIF_APPROVED_ROOT)), name="gif-files")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/version")
def get_version() -> dict:
    return {"version": VERSION, "git_sha": GIT_SHA, "started_at": STARTED_AT}


@app.get("/config")
def get_config(db: Session = Depends(get_db), here: Seen = Depends(seen)) -> dict:  # noqa: B008 - FastAPI DI idiom
    from app.core.config import settings
    from app.services.confirm_delay import confirm_delays
    from app.services.countdowns import super_hero_disabled_child_ids, super_hero_images
    from app.services.household import addresses, hidden_from_main_screen
    from app.services.language import get_language
    from app.services.reward_unit import get_reward_unit

    hero_off = super_hero_disabled_child_ids(db)
    hero_images = super_hero_images(db)
    hidden = hidden_from_main_screen(db)
    address = addresses((c.id, c.name) for c in settings.children)
    # Strict mode (ADR-0010): seconds before a tapped task can be confirmed. 0: no question.
    waits = {child_id: seconds if on else 0
             for child_id, (on, seconds) in confirm_delays(db, [c.id for c in settings.children]).items()}
    return {
        "children": [
            {
                "id": c.id, "name": c.name, "color": c.color, "coin_pool": c.coin_pool,
                "super_hero_enabled": c.id not in hero_off,
                "super_hero_images": hero_images[c.id],
                # Admin gets all children, always; a screen only its own.
                "on_main_screen": c.id not in hidden,
                "address": address[c.id],  # of the child's own screen (ADR-0079)
                "confirm_seconds": waits[c.id],
            }
            for c in settings.children if c.id in here
        ],
        # There are children, but none on this screen: not the same as a first start.
        "nobody_here": bool(settings.children) and not any(c.id in here for c in settings.children),
        "reward_unit": get_reward_unit(db),
        "language": get_language(db),
        # No child added yet: the only one is the sample child (ADR-0056): the kiosk says so.
        "demo": settings.demo_active,
    }
