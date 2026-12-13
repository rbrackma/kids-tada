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

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_client
from app.core.config import settings
from app.services.cookie_keeper import mark_pasted
from app.services.familylink_client import FamilyLinkAuthError, FamilyLinkClient, FamilyLinkError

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
def paste_cookie(payload: CookiePaste) -> dict:
    """Overwrites the module's cookie file. Takes effect on the very next
    call -- FamilyLinkClient re-reads the file every time, never caches it."""
    path = _cookie_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload.cookie, encoding="utf-8")
    # Remembered so the log can say how long this cookie lived (ADR-0052).
    mark_pasted(path)
    return {"status": "saved"}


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
