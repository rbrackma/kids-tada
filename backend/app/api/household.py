"""Admin's « Enfants » page, and the numbers that used to be in .env (ADR-0078).

Admin only: the kiosk reads the result from GET /config. Like the rest of Admin these rely on the
home network (ADR-0043).
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, create_model
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import HouseholdChild
from app.services import household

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
    from app.core.config import settings

    return not name or name in household.google_tokens() or name in {c.token_file for c in settings.children}


class ChildOut(BaseModel):
    id: str
    name: str
    color: str
    coin_pool: bool
    task_list_prefix: str
    google_file: str

    model_config = {"from_attributes": True}


class ChildrenOut(BaseModel):
    children: list[ChildOut]
    removed: list[ChildOut]
    google_tokens: list[str]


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
    return {
        "children": household.children(db), "removed": household.removed_children(db),
        "google_tokens": household.google_tokens(),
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
def remove_child(child_id: str, db: Session = DB) -> None:
    """Off every screen. Everything about the child is kept, and comes back with them."""
    household.remove_child(db, _child(db, child_id))


@router.post("/children/{child_id}/restore", response_model=ChildOut)
def restore_child(child_id: str, db: Session = DB):
    child = _child(db, child_id)
    household.restore_child(db, child)
    return child


@router.post("/google-token", status_code=201)
def save_google_token(body: TokenIn) -> dict[str, str]:
    """Kept encrypted (ADR-0076) and never given back."""
    try:
        return {"google_file": household.save_google_token(body.content)}
    except household.NotAGoogleToken as exc:
        raise HTTPException(status_code=422, detail="not_a_token") from exc


@router.get("/values")
def get_values(db: Session = DB) -> dict:
    return household.values(db)


@router.put("/values")
def put_values(body: ValuesIn, db: Session = DB) -> dict:  # type: ignore[valid-type]
    household.update_values(db, body.model_dump(exclude_none=True))  # type: ignore[attr-defined]
    return household.values(db)
