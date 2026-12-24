"""Document classification module.

Its own container, so a problem in reading PDFs can never take the kiosk's chores and
coins down with it, and so that the one thing here with write access to the scans folder
holds no secrets (see settings.py).
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .admin_api import router as admin_router
from .api import router
from .children import ChildrenSource
from .db import Store
from .disk import disk
from .service import DocumentService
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
    documents = DocumentService(settings, store, children)

    async def poll_forever() -> None:
        while True:
            try:
                await asyncio.to_thread(documents.scan_once)
            except Exception:
                logger.exception("Scan pass failed")
            await asyncio.sleep(settings.poll_interval)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.init()
        if not settings.scan_dir.is_dir():
            logger.warning(
                "Scans folder %s does not exist; nothing will be found until it does",
                settings.scan_dir,
            )
        if not settings.backend_url:
            logger.warning(
                "CLASSIFY_BACKEND_URL is empty: documents will be classified by subject "
                "but never assigned to a child"
            )
        poller = asyncio.create_task(poll_forever()) if settings.poll_interval > 0 else None
        yield
        if poller:
            poller.cancel()
        store.dispose()

    app = FastAPI(title="kids-tada-scanner-classifier", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.documents = documents
    app.state.children = children
    app.state.store = store

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://[^/]+:(12345|9999)$",
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Error-Code"],
    )
    app.include_router(router)
    app.include_router(admin_router)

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
            "scan_dir_exists": settings.scan_dir.is_dir(),
            "children": len(children.get()),
            "pending": len(documents.pending()),
        }

    return app


app = create_app()
