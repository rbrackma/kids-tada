"""GET /setup/status — the kiosk's first-run checklist (ADR-0056).

Read-only and child-reachable: it carries list titles, never a task, a token or a path. Every
check reuses the code the kiosk itself runs (`gtasks_sync.diagnose_child_setup`, the same list
matching; the built-in provider's own `setup_status`), so the checklist can't say ✅ while the
column stays empty.

Google is optional since Kids-TaDa lists (ADR-0063): with them as every child's source and no Google token
anywhere, step 2 reads "skipped" and the kiosk shows it as optional, not as something to do.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import DEMO_CHILD_ID, settings
from app.db.session import get_db
from app.models import TaskOccurrence
from app.services.tasks import _today_local

router = APIRouter(tags=["setup"])

# Google is asked at most once a minute, however many kiosks poll the checklist.
_CACHE_SECONDS = 60
_cache: tuple[float, dict] | None = None
_cache_lock = threading.Lock()


def clear_cache() -> None:
    """Forget the cached answer (tests)."""
    global _cache
    with _cache_lock:
        _cache = None


def _token_files_on_disk() -> list[Path]:
    """Google token files a parent has put in place before configuring any child."""
    folders = [Path(settings.secrets_dir), Path("..") / settings.secrets_dir, Path("."), Path("..")]
    found: dict[str, Path] = {}
    for folder in folders:
        if folder.is_dir():
            for path in sorted(folder.glob("*token*.json")):
                found.setdefault(path.name, path)
    return list(found.values())


def _google_state(per_child: list[dict]) -> str:
    """ok / missing / invalid / unreachable, for the household as a whole (Google as the source)."""
    states = [c["state"] for c in per_child]
    if states:
        if all(s == "token_missing" for s in states):
            return "missing"
        if any(s in ("token_invalid", "api_disabled") for s in states):
            return "invalid"
        if any(s == "unreachable" for s in states):
            return "unreachable"
        return "ok"
    tokens = _token_files_on_disk()
    if not tokens:
        return "missing"
    from google.auth.exceptions import RefreshError

    from app.services.gtasks_sync import build_service_for_token

    try:
        build_service_for_token(str(tokens[0])).tasklists().list(maxResults=1).execute()
    except RefreshError:
        return "invalid"
    except Exception:  # noqa: BLE001 - network, Google 5xx, a corrupt file: all "can't reach it"
        return "unreachable"
    return "ok"


def _builtin_google_state() -> str:
    """Kids-TaDa lists are the source: Google isn't needed. "skipped" unless a parent has put a
    token in place anyway (getting ready to switch), which is then checked as usual."""
    return _google_state([]) if _token_files_on_disk() else "skipped"


def _compute(db: Session) -> dict:
    from app.services import task_lists
    from app.services.gtasks_sync import diagnose_child_setup
    from app.services.task_provider import BuiltInTaskProvider

    real = [c for c in settings.children if not c.is_demo]
    today = _today_local()
    builtin = BuiltInTaskProvider()
    on_google = {c.id for c in real if task_lists.get_source(db, c.id) == "google"}
    per_child = [
        {"id": c.id, "name": c.name,
         **(diagnose_child_setup(c, today) if c.id in on_google else builtin.setup_status(c, today))}
        for c in real
    ]
    google = _google_state([c for c in per_child if c["id"] in on_google]) if on_google else _builtin_google_state()
    ticked = (
        db.query(TaskOccurrence.id)
        .filter(TaskOccurrence.child_id != DEMO_CHILD_ID, TaskOccurrence.undone_at.is_(None))
        .first()
        is not None
    )
    return {
        "demo": settings.demo_active,
        "children": len(real),
        "task_source": "google" if on_google else "builtin",  # "builtin": nobody uses Google
        "google": google,
        "per_child": per_child,
        "first_task_ticked": ticked,
        "secrets_dir": settings.secrets_dir,
    }


@router.get("/setup/status")
def setup_status(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    global _cache
    with _cache_lock:
        if _cache is not None and time.monotonic() - _cache[0] < _CACHE_SECONDS:
            return _cache[1]
    result = _compute(db)
    with _cache_lock:
        _cache = (time.monotonic(), result)
    return result
