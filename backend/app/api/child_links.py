"""Which Steam, Family Safety or Family Link account is which child's, for Admin (ADR-0078).

A thin proxy: each module keeps its own links, and reads the family's accounts with the parent's
sign-in that only it holds. 404 when the module isn't switched on, 502 when it doesn't answer.
"""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api import familylink, familysafety, steam
from app.core.config import settings

router = APIRouter(prefix="/admin/child-links", tags=["child-links"])

_MODULES = {"steam": steam, "family_safety": familysafety, "family_link": familylink}


class LinkIn(BaseModel):
    account_id: str | None = Field(default=None, max_length=100)


def _module(provider: str) -> Callable[..., Any]:
    if provider not in _MODULES:
        raise HTTPException(status_code=404, detail="No such module")
    return _MODULES[provider]._call


@router.get("/{provider}")
def get_links(provider: str) -> dict:
    return _module(provider)("GET", "/admin/links")


@router.put("/{provider}/{child_id}")
def put_link(provider: str, child_id: str, body: LinkIn) -> dict:
    if not any(c.id == child_id and not c.is_demo for c in settings.children):
        raise HTTPException(status_code=404, detail="No such child")
    return _module(provider)("PUT", f"/admin/links/{child_id}", {"account_id": body.account_id})
