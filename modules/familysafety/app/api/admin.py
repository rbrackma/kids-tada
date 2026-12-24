"""Admin controls for the Family Safety module (ADR-0066) -- not part of the provider contract.

- ``GET /admin/login``: the sign-in page. The parent signs in on Microsoft's own page,
  then pastes the address of the blank page they land on. No password passes here.
- ``GET /admin/family``: the family's members and their ids.
- ``GET /admin/status``: what Admin's section shows.
"""

from __future__ import annotations

import html
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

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
def login_page() -> str:
    return _LOGIN_PAGE.replace("%AUTHORIZE_URL%", html.escape(authorize_url(), quote=True))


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


_LOGIN_PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kids-TaDa · connexion Microsoft Family Safety</title>
<style>
  body{font-family:system-ui,sans-serif;background:#0b2a4a;color:#e8eef5;display:flex;justify-content:center;padding:2rem}
  main{max-width:34rem} li{margin:.8rem 0;line-height:1.45}
  a.go,button{display:inline-block;font-size:1rem;padding:.7rem 1.4rem;border-radius:10px;border:0;background:#4cc2ff;color:#0b2a4a;font-weight:600;cursor:pointer;text-decoration:none}
  button:disabled{opacity:.5} input{width:100%;box-sizing:border-box;font-size:1rem;padding:.6rem;border-radius:8px;border:0;margin:.5rem 0}
  .muted{color:#a9bfd4;font-size:.9rem} .ok{color:#8bd17c} .err{color:#ff9a8a}
</style></head><body><main>
<h1>Connexion Microsoft Family Safety</h1>
<p>Kids-TaDa se connecte au compte Microsoft d'un <b>parent</b> pour ajouter du temps d'ordinateur aux
enfants quand ils ont fini leurs listes. Le mot de passe se tape chez Microsoft, jamais ici.</p>
<ol>
<li><a class="go" href="%AUTHORIZE_URL%" target="_blank" rel="noreferrer">Ouvrir la page de Microsoft</a><br>
Connecte-toi avec le compte du parent.</li>
<li>Tu arrives sur une <b>page blanche</b> : c'est normal. Copie toute son adresse, en haut du navigateur.
Elle commence par <code>https://login.live.com/oauth20_desktop.srf?code=</code></li>
<li>Colle-la ici, sans attendre : elle ne sert qu'une fois.
<form id="f"><input id="a" autocomplete="off" spellcheck="false" aria-label="Adresse de la page blanche" required>
<button id="b">Connecter</button></form></li>
</ol>
<p id="msg" class="muted" role="status"></p>
<p class="muted">Cette connexion n'ouvre que Family Safety : ni les e-mails, ni les fichiers. Pour la couper :
account.microsoft.com → Confidentialité → applications et services, ou change le mot de passe.</p>
</main><script>
const f = document.getElementById('f'), a = document.getElementById('a'), b = document.getElementById('b'), msg = document.getElementById('msg');
const say = (cls, text) => { msg.className = cls; msg.textContent = text; };
f.onsubmit = async e => {
  e.preventDefault(); b.disabled = true; say('muted', 'Vérification chez Microsoft…');
  try {
    const r = await fetch('login', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({address: a.value})});
    const d = await r.json().catch(() => ({}));
    if (r.status === 422) say('err', "Cette adresse n'est pas la bonne : copie celle de la page blanche, juste après la connexion.");
    else if (!r.ok) say('err', 'Ça n’a pas marché : ' + (d.detail || r.status) + ' Recommence à l’étape 1.');
    else if (d.status === 'done') { a.value = ''; say('ok', 'Connecté ! Tu peux fermer cette page.'); }
    else say('err', 'Refusé : seul un parent de la famille Microsoft des enfants peut connecter Kids-TaDa. Rien n’a changé.');
  } catch (err) { say('err', 'Le module ne répond pas. Réessaie plus tard.'); }
  b.disabled = false;
};
</script></body></html>
"""
