import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.bonuses import router as bonuses_router
from app.api.debug import router as debug_router
from app.api.tasks import router as tasks_router
from app.core.config import ENV_FILE, ChildConfig
from app.core.version import GIT_SHA, STARTED_AT, VERSION
from app.db.session import init_db

logger = logging.getLogger("uvicorn.error")


def log_google_tasks_startup_status(children: list[ChildConfig]) -> None:
    if not children:
        logger.warning(
            "No children are configured. Populate %s with CHILD_1_ID, CHILD_1_NAME, "
            "CHILD_1_TASK_LIST_PREFIX, and CHILD_1_COLOR. No Google Tasks API check was run.",
            ENV_FILE,
        )
        return

    logger.info("Checking Google Tasks API access for %d configured child(ren)", len(children))
    for position, child in enumerate(children, start=1):
        if not child.task_list_prefix:
            logger.warning(
                "CHILD_%d_TASK_LIST_PREFIX is empty. Set it in %s to the exact prefix "
                "of this child's Google Tasks list titles.",
                position,
                ENV_FILE,
            )

    from app.services.gtasks_sync import validate_google_tasks_access

    for token_file in {child.token_file for child in children}:
        validate_google_tasks_access(token_file)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.core.config import settings

    init_db()
    log_google_tasks_startup_status(settings.children)
    # TODO: start APScheduler Google Tasks sync job using settings.gtasks_sync_interval_seconds
    yield
    # TODO: shutdown scheduler


app = FastAPI(title="kids-tada", version=VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    # Host-agnostic on purpose: a LAN client hits the Screen/Admin apps by the NAS's
    # own IP or hostname, never "localhost" — only the two frontend ports are fixed.
    allow_origin_regex=r"^https?://[^/]+:(12345|9999)$",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(tasks_router)
app.include_router(bonuses_router)
app.include_router(debug_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/version")
def get_version() -> dict:
    return {"version": VERSION, "git_sha": GIT_SHA, "started_at": STARTED_AT}


@app.get("/config")
def get_config() -> dict:
    from app.core.config import settings

    return {
        "children": [
            {"id": c.id, "name": c.name, "color": c.color, "coin_pool": c.coin_pool}
            for c in settings.children
        ]
    }
