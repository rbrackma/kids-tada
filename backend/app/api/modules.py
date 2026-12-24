"""Which containers are running and answering, for the Admin app's status panel (ADR-0043).

Read-only: it asks the other containers whether they are up and reports what they said. It cannot
start, stop or change anything.
"""

from dataclasses import asdict
from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel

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
def kiosk_modules() -> dict:
    """For the kiosk: the modules that need a parent (⚙️), and all of them with their state (❓ Help)."""
    return {"problems": kiosk_problems(), "modules": kiosk_overview()}
