"""Admin controls for the Steam module (ADR-0048) -- not part of the provider contract.

- ``GET /admin/login``: a page with a QR code to scan with the parent's Steam
  mobile app. That is the whole sign-in: no password, no cookie, nothing to
  paste. It replaces Family Link's cookie paste (ADR-0046's missing Admin UI).
- ``POST /admin/pin``: the Family PIN, only if Steam turns out to want one for writes.
- ``GET /admin/status``, ``GET /admin/family``: what a parent checks during setup.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_reader, read_pin
from app.core.config import settings
from app.db.session import get_db
from app.services import child_links
from app.services.pause import pause
from app.services.secret_file import KEY_PROBLEM, SecretStorageError, ensure_key, write_secret
from app.services.steam_client import (
    QRChallenge,
    QRLoginExpired,
    SteamAuthError,
    SteamClient,
    SteamError,
)

router = APIRouter(prefix="/admin", tags=["admin"])

_ROLES = {"0": "adult", "1": "adult", "2": "child"}  # EFamilyGroupRole; SPIKE: confirm numbering

# One QR sign-in at a time, held in memory only (a restart simply needs a new code).
_pending: dict[str, QRChallenge] = {}
_pending_lock = threading.Lock()


class LoginStart(BaseModel):
    qr_svg: str  # data: URI of the QR code -- never contains a credential
    url: str


class LoginPoll(BaseModel):
    status: str  # pending | done | expired | idle | refused (not a parent: discarded)
    detail: str | None = None
    qr_svg: str | None = None  # set when Steam rotated the code
    account_name: str | None = None
    expires_at: datetime | None = None


class PinIn(BaseModel):
    pin: str  # empty removes it


class AdminStatusOut(BaseModel):
    configured_children: list[str]
    signed_in: bool
    sign_in_valid: bool | None  # None = never signed in
    steamid: str | None = None
    account_name: str | None = None
    expires_at: datetime | None = None
    pin_set: bool
    grant_method: str
    detail: str = ""


class FamilyMember(BaseModel):
    steamid: str
    role: str
    configured_as: str | None


class FamilyOut(BaseModel):
    family_groupid: str | None
    name: str | None
    members: list[FamilyMember]


def _qr_data_uri(url: str) -> str:
    import segno

    # Not svg_inline(): that omits the xmlns an <img> needs, and the browser draws nothing.
    return segno.make(url, error="m").svg_data_uri(scale=8, border=2)


def _credentials_path() -> Path:
    return Path(settings.steam_module_credentials_file)


@router.post("/login/start", response_model=LoginStart)
def login_start(client: SteamClient = Depends(get_client)) -> LoginStart:  # noqa: B008 - FastAPI DI idiom
    try:
        ensure_key()  # before the parent takes their phone out, not after
    except SecretStorageError as exc:
        raise HTTPException(status_code=503, detail=KEY_PROBLEM) from exc
    try:
        challenge = client.begin_qr_login("Kids-TaDa")
    except SteamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    with _pending_lock:
        _pending["current"] = challenge
    return LoginStart(qr_svg=_qr_data_uri(challenge.url), url=challenge.url)


@router.post("/login/poll", response_model=LoginPoll)
def login_poll(client: SteamClient = Depends(get_client)) -> LoginPoll:  # noqa: B008 - FastAPI DI idiom
    with _pending_lock:
        challenge = _pending.get("current")
    if challenge is None:
        return LoginPoll(status="idle")
    try:
        creds, new = client.poll_qr_login(challenge)
    except QRLoginExpired:
        with _pending_lock:
            _pending.pop("current", None)
        return LoginPoll(status="expired")
    except SteamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    rotated = new.url != challenge.url
    with _pending_lock:
        _pending["current"] = new
    if creds is None:
        return LoginPoll(status="pending", qr_svg=_qr_data_uri(new.url) if rotated else None)
    with _pending_lock:
        _pending.pop("current", None)
    refused = client.check_parent(creds, [c.steamid for c in settings.children])
    if refused:
        # Never saved: whoever approved isn't a parent of these children (a child
        # scanning the kiosk's QR with their own Steam app lands here).
        return LoginPoll(status="refused", detail=refused)
    creds.save(_credentials_path())
    pause.forget()
    return LoginPoll(status="done", account_name=creds.account_name, expires_at=creds.expires_at)


@router.get("/login", response_class=HTMLResponse)
def login_page() -> str:
    return _LOGIN_PAGE


@router.post("/pin")
def set_pin(payload: PinIn) -> dict:
    path = Path(settings.steam_module_pin_file)
    if not payload.pin.strip():
        path.unlink(missing_ok=True)
        return {"status": "removed"}
    try:
        write_secret(path, payload.pin.strip())
    except SecretStorageError as exc:
        raise HTTPException(status_code=503, detail=KEY_PROBLEM) from exc
    return {"status": "saved"}


@router.get("/status", response_model=AdminStatusOut)
def status(client: SteamClient = Depends(get_reader)) -> AdminStatusOut:  # noqa: B008 - FastAPI DI idiom
    out = AdminStatusOut(
        configured_children=[c.id for c in settings.children],
        signed_in=_credentials_path().exists(), sign_in_valid=None,
        pin_set=read_pin() is not None, grant_method=settings.steam_grant_method,
    )
    if not out.signed_in:
        out.detail = "Not signed in yet -- open /admin/login."
        return out
    try:
        creds = client.credentials()
        out.steamid, out.account_name, out.expires_at = creds.steamid, creds.account_name, creds.expires_at
        client.health_check()
        out.sign_in_valid = True
    except SteamAuthError as exc:
        out.sign_in_valid, out.detail = False, f"Steam sign-in expired — sign in again ({exc})"
    except SteamError as exc:
        out.sign_in_valid, out.detail = False, str(exc)
    return out


@router.get("/family", response_model=FamilyOut)
def family(client: SteamClient = Depends(get_reader)) -> FamilyOut:  # noqa: B008 - FastAPI DI idiom
    """Every member of the signed-in account's Steam Family -- where a parent
    could look up a child's SteamID by hand. Admin uses /links."""
    try:
        data = client.get_family()
    except SteamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    group = data.get("family_group") or {}
    by_steamid = {c.steamid: c.id for c in settings.children}
    members = [
        FamilyMember(
            steamid=str(m.get("steamid")),
            role=_ROLES.get(str(m.get("role")), str(m.get("role"))),
            configured_as=by_steamid.get(str(m.get("steamid"))),
        )
        for m in group.get("members") or []
    ]
    groupid = data.get("family_groupid")
    return FamilyOut(family_groupid=str(groupid) if groupid else None, name=group.get("name"), members=members)


def sign_in_days_left(client: SteamClient, now: datetime | None = None) -> int | None:
    """Whole days until the refresh token expires, or None when not signed in."""
    try:
        creds = client.credentials()
    except SteamAuthError:
        return None
    return max(0, (creds.expires_at - (now or datetime.now(UTC))).days)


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
    return {c.id: c.steamid for c in settings.children}


@router.get("/links", response_model=LinksOut)
def links(client: SteamClient = Depends(get_reader)) -> LinksOut:  # noqa: B008 - FastAPI DI idiom
    """Which account is which child's, and the family's accounts to choose from (ADR-0078)."""
    try:
        members = (client.get_family().get("family_group") or {}).get("members") or []
        # Steam gives numbers only: Admin links each to its public Steam page.
        accounts = [AccountOut(id=str(m.get("steamid")), name="", child=str(m.get("role")) == "2") for m in members]
    except SteamError:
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
<title>Kids-TaDa · connexion Steam</title>
<style>
  body{font-family:system-ui,sans-serif;background:#1b2838;color:#e8eef5;display:flex;justify-content:center;padding:2rem}
  main{max-width:28rem;text-align:center}
  img{background:#fff;border-radius:12px;width:16rem;height:16rem;margin:1rem auto;display:block} img[hidden]{display:none}
  button{font-size:1rem;padding:.7rem 1.4rem;border-radius:10px;border:0;background:#66c0f4;color:#10202f;font-weight:600;cursor:pointer}
  p{line-height:1.45} .muted{color:#9fb2c4;font-size:.9rem} .ok{color:#8bd17c} .err{color:#ff9a8a}
</style></head><body><main>
<h1>Connexion Steam</h1>
<p>Kids-TaDa se connecte au compte <b>parent</b> Steam pour ajouter du temps de jeu aux enfants
quand ils ont fini leurs listes. Aucun mot de passe : tu valides avec l'application Steam.</p>
<button id="go">Afficher le QR code</button>
<img id="qr" alt="QR code de connexion Steam" hidden>
<p id="msg" class="muted"></p>
<p class="muted">Dans l'application <b>Steam</b> du téléphone (compte parent) : onglet <b>Steam Guard</b>
(le bouclier) → <b>scanner un QR code</b> → <b>Approuver</b>.</p>
</main><script>
const qr = document.getElementById('qr'), msg = document.getElementById('msg'), go = document.getElementById('go');
let timer = null;
async function post(path) {
  const r = await fetch(path, {method: 'POST'});
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status);
  return r.json();
}
go.onclick = async () => {
  clearInterval(timer); msg.className = 'muted'; msg.textContent = 'Demande à Steam…';
  try {
    const s = await post('login/start');
    qr.src = s.qr_svg; qr.hidden = false; msg.textContent = 'En attente de ta validation dans l’application Steam…';
    timer = setInterval(async () => {
      try {
        const p = await post('login/poll');
        if (p.qr_svg) qr.src = p.qr_svg;
        if (p.status === 'done') {
          clearInterval(timer); qr.hidden = true; msg.className = 'ok';
          msg.textContent = `Connecté : ${p.account_name || 'compte parent'} — valable jusqu’au ${new Date(p.expires_at).toLocaleDateString('fr-FR')}.`;
        } else if (p.status === 'refused') {
          clearInterval(timer); qr.hidden = true; msg.className = 'err';
          msg.textContent = 'Refusé : seul un compte parent de la famille Steam peut connecter Kids-TaDa.';
        } else if (p.status === 'expired' || p.status === 'idle') {
          clearInterval(timer); qr.hidden = true; msg.className = 'err';
          msg.textContent = 'Le QR code a expiré. Clique à nouveau sur le bouton.';
        }
      } catch (e) { clearInterval(timer); msg.className = 'err'; msg.textContent = 'Erreur : ' + e.message; }
    }, 3000);
  } catch (e) { msg.className = 'err'; msg.textContent = 'Erreur : ' + e.message; }
};
</script></body></html>
"""
