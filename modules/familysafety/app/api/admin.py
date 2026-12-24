"""Admin controls for the Family Safety module (ADR-0066) -- not part of the provider contract.

- ``GET /admin/login``: the sign-in page. The parent signs in on Microsoft's own page,
  then pastes the address of the blank page they land on. No password passes here.
- ``GET /admin/family``: the family's members and their ids.
- ``GET /admin/status``: what Admin's section shows.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api import login_page as login_page_texts
from app.api.deps import credentials_path, get_client, get_reader
from app.core.config import settings
from app.db.session import get_db
from app.services import child_links
from app.services.familysafety_client import (
    FamilySafetyAuthError,
    FamilySafetyClient,
    FamilySafetyError,
    authorize_url,
    code_from_address,
)
from app.services.secret_file import KEY_PROBLEM, SecretStorageError, ensure_key

router = APIRouter(prefix="/admin", tags=["admin"])


class LoginIn(BaseModel):
    address: str  # the blank page's address, with its one-use code


class LoginOut(BaseModel):
    status: str  # done | refused
    detail: str | None = None


class StatusOut(BaseModel):
    configured_children: list[str]
    signed_in: bool
    # None: never signed in, or Microsoft can't be asked right now (see `detail`).
    sign_in_valid: bool | None
    signed_in_at: datetime | None = None
    grant_method: str
    detail: str = ""


class Member(BaseModel):
    id: str
    first_name: str
    role: str
    supervised: bool
    configured_as: str | None


def new_client(creds) -> FamilySafetyClient:
    """A client for a sign-in that isn't accepted yet: kept in memory only."""
    return FamilySafetyClient(credentials=creds)


@router.post("/login", response_model=LoginOut)
def login(payload: LoginIn, client: FamilySafetyClient = Depends(get_client)) -> LoginOut:  # noqa: B008 - FastAPI DI idiom
    try:
        code = code_from_address(payload.address)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        ensure_key()  # first: the pasted address works only once
    except SecretStorageError as exc:
        raise HTTPException(status_code=503, detail=KEY_PROBLEM) from exc
    try:
        creds = client.exchange_code(code)
        candidate = new_client(creds)
        refused = candidate.check_parent(creds, [c.member_id for c in settings.children])
        if refused:
            return LoginOut(status="refused", detail=refused)  # never saved; the old one stays
        candidate.credentials().save(credentials_path())
    except FamilySafetyError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return LoginOut(status="done")


@router.get("/login", response_class=HTMLResponse)
def login_page(lang: str | None = None, accept_language: str | None = Header(default=None)) -> str:
    return login_page_texts.page(login_page_texts.page_language(lang, accept_language), authorize_url())


def sign_in_state(client: FamilySafetyClient) -> tuple[bool, bool | None, str]:
    """(signed in, still valid, why not)."""
    if not credentials_path().exists():
        return False, None, "Not signed in to Microsoft yet."
    try:
        client.health_check()
        return True, True, ""
    except FamilySafetyAuthError as exc:
        return True, False, str(exc)
    except FamilySafetyError as exc:  # Microsoft's trouble, not a verdict on the sign-in
        return True, None, str(exc)


@router.get("/status", response_model=StatusOut)
def status(client: FamilySafetyClient = Depends(get_reader)) -> StatusOut:  # noqa: B008 - FastAPI DI idiom
    signed_in, valid, detail = sign_in_state(client)
    since = None
    if signed_in:
        try:
            since = client.credentials().signed_in_at or None
        except FamilySafetyAuthError:
            pass
    return StatusOut(
        configured_children=[c.id for c in settings.children], signed_in=signed_in,
        sign_in_valid=valid, signed_in_at=since,
        grant_method=settings.familysafety_grant_method, detail=detail,
    )


@router.get("/family", response_model=list[Member])
def family(client: FamilySafetyClient = Depends(get_reader)) -> list[Member]:  # noqa: B008 - FastAPI DI idiom
    try:
        members = client.get_members()
    except FamilySafetyError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    by_member = {c.member_id: c.id for c in settings.children}
    return [Member(**m, configured_as=by_member.get(m["id"])) for m in members]


class AccountOut(BaseModel):
    id: str
    name: str  # empty when the service gives none
    child: bool  # a supervised account: what a parent is looking for


class LinksOut(BaseModel):
    links: dict[str, str]  # kiosk child id -> account id
    # None: the family can't be read now (not signed in, or the service doesn't answer).
    accounts: list[AccountOut] | None


class LinkIn(BaseModel):
    account_id: str | None = Field(default=None, max_length=100)  # None unlinks


def _links() -> dict[str, str]:
    return {c.id: c.member_id for c in settings.children}


@router.get("/links", response_model=LinksOut)
def links(client: FamilySafetyClient = Depends(get_reader)) -> LinksOut:  # noqa: B008 - FastAPI DI idiom
    """Which account is which child's, and the family's accounts to choose from (ADR-0078)."""
    try:
        accounts = [AccountOut(id=m["id"], name=m["first_name"], child=m["supervised"]) for m in client.get_members()]
    except FamilySafetyError:
        accounts = None
    return LinksOut(links=_links(), accounts=accounts)


@router.put("/links/{child_id}")
def put_link(child_id: str, payload: LinkIn, db: Session = Depends(get_db)) -> dict[str, str]:  # noqa: B008 - FastAPI DI idiom
    try:
        child_links.set_link(db, child_id, (payload.account_id or "").strip() or None)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _links()
