"""Which containers are running and answering, for the Admin app's status panel (ADR-0043).

It asks the other containers whether they are up and reports what they said. It cannot start or stop
any. The one thing it changes: the saved sign-in of a module that is switched off (ADR-0089).
"""

from dataclasses import asdict
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import leftovers
from app.services.modules import kiosk_overview, kiosk_problems, module_statuses

router = APIRouter(tags=["modules"])


class NoteOut(BaseModel):
    """A sentence as a code and its values: Admin writes it in the household's language (ADR-0051)."""

    code: str
    params: dict[str, str | int] = {}


class ModuleOut(BaseModel):
    container: str
    title: str
    description: str
    optional: bool
    # The compose profile that switches it on (COMPOSE_PROFILES), when it has one.
    profile: str | None
    # up | down | off | unknown — see services/modules.py for what each means.
    state: str
    detail: str
    # Running, but not doing its job (e.g. no child is linked to its account).
    warning: str
    # The same two, translatable; the French strings above stay for an older Admin.
    detail_notes: list[NoteOut] = []
    warning_note: NoteOut | None = None
    docs: str | None
    version: str | None
    git_sha: str | None
    started_at: str | None


class ModulesOut(BaseModel):
    checked_at: datetime
    modules: list[ModuleOut]


@router.get("/modules", response_model=ModulesOut)
def list_modules() -> ModulesOut:
    return ModulesOut(
        checked_at=datetime.now(UTC),
        modules=[ModuleOut(**asdict(status)) for status in module_statuses()],
    )


@router.get("/kiosk/modules")
def kiosk_modules(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """For the kiosk: the modules that need a parent (⚙️), and all of them with their state (❓ Help)."""
    return {"problems": kiosk_problems() + leftovers.kiosk_problems(db), "modules": kiosk_overview()}


class LeftoverOut(BaseModel):
    container: str
    kept: bool


@router.get("/admin/leftovers", response_model=list[LeftoverOut])
def list_leftovers(db: Session = Depends(get_db)) -> list[LeftoverOut]:  # noqa: B008 - FastAPI DI idiom
    """The switched-off modules whose sign-in is still saved (ADR-0089). Never the sign-in itself."""
    return [LeftoverOut(**asdict(left)) for left in leftovers.find(db)]


@router.post("/admin/leftovers/{container}/keep", status_code=204)
def keep_leftover(container: str, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    try:
        leftovers.keep(db, container)
    except leftovers.NotALeftover as exc:
        raise HTTPException(status_code=409, detail="Nothing to decide for this module") from exc


@router.delete("/admin/leftovers/{container}", status_code=204)
def erase_leftover(container: str, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    """For good. Refused while the module is switched on: « Déconnecter » is the way there."""
    try:
        leftovers.erase(db, container)
    except leftovers.NotALeftover as exc:
        raise HTTPException(status_code=409, detail="This module is in use, or has no saved sign-in") from exc
