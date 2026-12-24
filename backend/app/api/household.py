"""Admin's « Enfants » page, and the numbers that used to be in .env (ADR-0078).

Admin only: the kiosk reads the result from GET /config. Like the rest of Admin these rely on the
home network (ADR-0043).
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, create_model
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import HouseholdChild
from app.services import household
from app.services.confirm_delay import MAX_SECONDS, MIN_SECONDS, confirm_delays, set_confirm_delay
from app.services.pause import pause

router = APIRouter(prefix="/admin/household", tags=["household"])

DB = Depends(get_db)


class ChildIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    coin_pool: bool = False
    task_list_prefix: str = Field(default="", max_length=100)
    google_file: str = Field(default="", max_length=100)

    def cleaned(self) -> dict:
        data = {k: v.strip() if isinstance(v, str) else v for k, v in self.model_dump().items()}
        if not data["name"]:
            raise HTTPException(status_code=422, detail="A child needs a name")
        # A name, never a path. One set by hand in .env before stays allowed: see `_known_file`.
        if not _known_file(data["google_file"]):
            raise HTTPException(status_code=422, detail="No such token file")
        return data


def _known_file(name: str) -> bool:
    return not name or name in household.google_tokens() or name in {c.token_file for c in settings.children}


class ChildOut(BaseModel):
    id: str
    name: str
    color: str
    coin_pool: bool
    task_list_prefix: str
    google_file: str

    model_config = {"from_attributes": True}


class MainScreenIn(BaseModel):
    shown: bool


class ConfirmDelay(BaseModel):
    enabled: bool
    seconds: int = Field(ge=MIN_SECONDS, le=MAX_SECONDS)


class RemoveIn(BaseModel):
    name: str = Field(max_length=100)


class ChildrenOut(BaseModel):
    children: list[ChildOut]
    removed: list[ChildOut]
    google_tokens: list[str]
    deletion_only_on_nas: bool
    hidden_from_main_screen: list[str]
    addresses: dict[str, str]
    confirm_delays: dict[str, ConfirmDelay]


class TokenIn(BaseModel):
    content: str = Field(min_length=2, max_length=20_000)


ValuesIn = create_model(
    "ValuesIn",
    **{name: (int | None, Field(default=None, ge=low, le=high)) for name, (low, high) in household.NUMBERS.items()},
    school_module=(Literal["pronote", "schulmanager"] | None, None),
)


def _child(db: Session, child_id: str) -> HouseholdChild:
    child = db.get(HouseholdChild, child_id)
    if child is None:
        raise HTTPException(status_code=404, detail="No such child")
    return child


@router.get("/children", response_model=ChildrenOut)
def list_children(db: Session = DB):
    children = household.children(db)
    delays = confirm_delays(db, [c.id for c in children])
    return {
        "children": children, "removed": household.removed_children(db),
        "deletion_only_on_nas": settings.child_deletion_only_on_nas,
        "google_tokens": household.google_tokens(),
        "addresses": household.addresses((c.id, c.name) for c in children),
        "hidden_from_main_screen": sorted(household.hidden_from_main_screen(db)),
        "confirm_delays": {child_id: {"enabled": on, "seconds": seconds} for child_id, (on, seconds) in delays.items()},
    }


@router.post("/children", response_model=ChildOut, status_code=201)
def add_child(body: ChildIn, db: Session = DB):
    return household.add_child(db, **body.cleaned())


@router.put("/children/{child_id}", response_model=ChildOut)
def update_child(child_id: str, body: ChildIn, db: Session = DB):
    child = _child(db, child_id)
    household.update_child(db, child, **body.cleaned())
    return child


@router.delete("/children/{child_id}", status_code=204)
def remove_child(child_id: str, body: RemoveIn, db: Session = DB) -> None:
    """Off every screen, once the child's name is typed. Everything about the child is kept, and
    comes back with them. Refused when the household locked it (CHILD_DELETION_ONLY_ON_NAS)."""
    child = _child(db, child_id)
    if settings.child_deletion_only_on_nas:
        raise HTTPException(status_code=403, detail="only_on_nas")
    if not household.same_name(body.name, child.name):
        raise HTTPException(status_code=422, detail="wrong_name")
    household.remove_child(db, child)


@router.put("/children/{child_id}/main-screen", status_code=204)
def put_on_main_screen(child_id: str, body: MainScreenIn, db: Session = DB) -> None:
    """Whether the kiosk everybody shares shows this child. Nothing of theirs is lost."""
    _child(db, child_id)
    household.set_on_main_screen(db, child_id, body.shown)


@router.put("/children/{child_id}/confirm-delay", status_code=204)
def put_confirm_delay(child_id: str, body: ConfirmDelay, db: Session = DB) -> None:
    """Strict mode for this child (ADR-0010): on or off, and how long the kiosk waits."""
    _child(db, child_id)
    set_confirm_delay(db, child_id, body.enabled, body.seconds)


@router.post("/children/{child_id}/restore", response_model=ChildOut)
def restore_child(child_id: str, db: Session = DB):
    child = _child(db, child_id)
    household.restore_child(db, child)
    return child


@router.post("/google-token", status_code=201)
def save_google_token(body: TokenIn) -> dict[str, str]:
    """Tried with Google first, then kept encrypted (ADR-0076) and never given back."""
    try:
        return {"google_file": household.save_google_token(body.content)}
    except household.NotAGoogleToken as exc:
        raise HTTPException(status_code=502 if exc.code == "unreachable" else 422, detail=exc.code) from exc


@router.get("/google-check")
def check_google(file: str) -> dict[str, str]:
    """Whether Google still accepts a token that is already here. Only a state, never its content."""
    from app.services.gtasks_sync import connection_state

    if not file or not _known_file(file):
        raise HTTPException(status_code=404, detail="No such token file")
    return {"state": pause.once(("google", file), lambda: connection_state(file))}


@router.get("/values")
def get_values(db: Session = DB) -> dict:
    return household.values(db)


@router.put("/values")
def put_values(body: ValuesIn, db: Session = DB) -> dict:  # type: ignore[valid-type]
    household.update_values(db, body.model_dump(exclude_none=True))  # type: ignore[attr-defined]
    return household.values(db)
