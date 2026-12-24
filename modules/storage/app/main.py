"""Storage observer module (ADR-0038).

Its own container, and read-only by construction: the folder it watches is mounted `:ro`, it
holds no secrets (the OneDrive sign-in lives in the sync engine's container, not here), and
nothing in it opens a file for writing. It reports; it never touches.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import router
from .children import ChildrenSource
from .db import Store
from .disk import disk
from .service import WatchService
from .settings import Settings

logger = logging.getLogger("uvicorn.error")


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


def create_app(settings: Settings | None = None, children: ChildrenSource | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    children = children or ChildrenSource(settings.backend_url, settings.children_cache_seconds)
    store = Store(settings.database_url)
    watch = WatchService(settings, store, children)

    async def poll_forever() -> None:
        while True:
            try:
                await asyncio.to_thread(watch.scan_once)
            except Exception:
                logger.exception("Scan pass failed")
            await asyncio.sleep(settings.poll_interval)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.init()
        if not settings.root.is_dir():
            logger.warning(
                "Storage folder %s is not there; nothing will be watched until it is", settings.root
            )
        if not settings.backend_url:
            logger.warning(
                "STORAGE_BACKEND_URL is empty: there are no children, so nothing to watch"
            )
        poller = asyncio.create_task(poll_forever()) if settings.poll_interval > 0 else None
        yield
        if poller:
            poller.cancel()
        store.dispose()

    app = FastAPI(title="kids-tada-storage", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.watch = watch
    app.state.children = children
    app.state.store = store

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://[^/]+:(12345|9999)$",
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Total-Count"],
    )
    app.include_router(router)

    @app.get("/memory")
    def memory() -> dict:
        """Cheap, unlike /health (no outside call): what the backend polls (ADR-0054)."""
        return {"memory_mib": _memory_mib()}

    @app.get("/disk")
    def disk_space() -> dict:
        """What this container takes on the disk; the backend asks a few times a day (ADR-0086)."""
        return disk()

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "memory_mib": _memory_mib(),
            "root_exists": settings.root.is_dir(),
            "children": len(children.get()),
        }

    return app


app = create_app()
