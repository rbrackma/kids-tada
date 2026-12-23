"""Admin controls for the Family Link module (ADR-0046 step 3).

Not part of the provider contract -- this module's own parent-facing
controls, mirroring the shape of modules/pronote/app/api/admin.py. The
central piece is the cookie paste: "the parent signs in to Google in their
normal desktop browser, copies the cookie header ..., and pastes it into the
module's Admin tab" (ADR-0046). There is no Admin-app tab calling this yet
-- that is the remaining frontend piece -- but the endpoint it will call is
this one.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client
from app.core.config import settings
from app.db.session import get_db
from app.services import cookie_journal
from app.services.cookie_keeper import mark_pasted
from app.services.familylink_client import FamilyLinkAuthError, FamilyLinkClient, FamilyLinkError
from app.services.secret_file import KEY_PROBLEM, SecretStorageError, write_secret

router = APIRouter(prefix="/admin", tags=["admin"])


class CookiePaste(BaseModel):
    cookie: str


class AdminStatusOut(BaseModel):
    configured_children: list[str]
    cookie_file_present: bool
    # None = no cookie file to check yet; otherwise whether the last check succeeded.
    cookie_valid: bool | None
    detail: str = ""


def _cookie_path() -> Path:
    return Path(settings.familylink_module_cookie_file)


@router.post("/cookie")
def paste_cookie(payload: CookiePaste, db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """Overwrites the module's cookie file. Takes effect on the very next
    call -- FamilyLinkClient re-reads the file every time, never caches it."""
    path = _cookie_path()
    try:
        write_secret(path, payload.cookie)
    except SecretStorageError as exc:
        raise HTTPException(status_code=503, detail=KEY_PROBLEM) from exc
    # Remembered so the log can say how long this cookie lived (ADR-0052).
    mark_pasted(path)
    # And a new entry in the session journal: its life is followed from here.
    cookie_journal.start(db, path, "paste")
    return {"status": "saved"}


@router.get("/sessions")
def sessions(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """The session journal (ADR-0052): the latest pasted sessions, how long each lasted,
    its refreshes and the events just before it ended. Cookie names only, never values."""
    return {
        "check_seconds": settings.familylink_cookie_check_seconds,
        "rotate_seconds": settings.familylink_cookie_rotate_seconds,
        "sessions": cookie_journal.report(db),
    }


@router.delete("/sessions/history")
def delete_sessions(db: Session = Depends(get_db)) -> dict[str, int]:  # noqa: B008 - FastAPI DI idiom
    """Empties the journal, except the session in use now (ADR-0067)."""
    return {"deleted": cookie_journal.delete_ended(db)}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: int, db: Session = Depends(get_db)) -> dict[str, int]:  # noqa: B008 - FastAPI DI idiom
    deleted = cookie_journal.delete_ended(db, session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="No such ended session")
    return {"deleted": deleted}


@router.get("/status", response_model=AdminStatusOut)
def status(client: FamilyLinkClient = Depends(get_client)) -> AdminStatusOut:  # noqa: B008 - FastAPI DI idiom
    present = _cookie_path().exists()
    if not present:
        return AdminStatusOut(
            configured_children=[c.id for c in settings.children],
            cookie_file_present=False,
            cookie_valid=None,
            detail="No cookie pasted yet.",
        )
    try:
        client.health_check()
        return AdminStatusOut(
            configured_children=[c.id for c in settings.children],
            cookie_file_present=True,
            cookie_valid=True,
        )
    except FamilyLinkAuthError as exc:
        return AdminStatusOut(
            configured_children=[c.id for c in settings.children],
            cookie_file_present=True,
            cookie_valid=False,
            detail=f"Family Link sign-in expired — paste new cookies ({exc})",
        )
    except FamilyLinkError as exc:
        return AdminStatusOut(
            configured_children=[c.id for c in settings.children],
            cookie_file_present=True,
            cookie_valid=False,
            detail=str(exc),
        )
