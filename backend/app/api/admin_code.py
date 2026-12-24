"""The 6-digit code of Admin (ADR-0049), and what stays open without it."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.error_codes import coded
from app.db.secret_store import SecretStorageError
from app.db.session import get_db
from app.services import admin_code, screens

logger = logging.getLogger("uvicorn.error")

router = APIRouter(prefix="/admin/lock", tags=["admin-lock"])

COOKIE = "kids_tada_admin"

# What the wall screen, a phone with the kiosk and the modules need: the only addresses that answer
# without the code. A new one is closed until it is written here, so ask first: "a child opens it: what
# do they see, what can they change?". Exactly as declared in the routes; the tests check that they
# exist, and that the kiosk calls no other.
OPEN = {
    ("GET", "/health"), ("GET", "/version"), ("GET", "/config"), ("GET", "/setup/status"),
    ("GET", "/admin/lock"), ("POST", "/admin/lock/open"),
    ("GET", "/children/{child_id}/tasks"),
    ("POST", "/children/{child_id}/tasks/{task_occurrence_id}/complete"),
    ("GET", "/children/{child_id}/bonuses"), ("POST", "/children/{child_id}/bonuses/{bonus_id}/claim"),
    ("GET", "/children/{child_id}/rewards"), ("GET", "/rewards/common"),
    ("GET", "/children/{child_id}/homework"), ("POST", "/children/{child_id}/homework/{homework_id}/complete"),
    ("GET", "/children/{child_id}/grades"), ("POST", "/children/{child_id}/grades/{grade_id}/acknowledge"),
    ("GET", "/children/{child_id}/timetable"),
    ("GET", "/children/{child_id}/documents"),
    ("POST", "/children/{child_id}/documents/{doc_id}/file"),
    ("POST", "/children/{child_id}/documents/{doc_id}/trash"),
    ("GET", "/children/{child_id}/gifs"),
    ("GET", "/children/{child_id}/screen-time/rewards"),
    ("POST", "/children/{child_id}/screen-time/rewards/{reward_id}/claim"),
    # The superheroes are started from the kiosk (ADR-0047).
    ("POST", "/countdowns"), ("GET", "/super-stop-options"),
    ("GET", "/children/{child_id}/countdown"), ("GET", "/children/{child_id}/countdowns"),
    ("POST", "/children/{child_id}/countdowns/{countdown_id}/acknowledge"),
    ("POST", "/children/{child_id}/countdowns/{countdown_id}/admit"),
    ("POST", "/children/{child_id}/countdowns/{countdown_id}/extra-tasks/{index}/tick"),
    ("GET", "/kiosk/children/{child_id}/playtime"), ("GET", "/kiosk/children/{child_id}/playtime/linked"),
    ("GET", "/kiosk/children/{child_id}/year-review"),
    ("GET", "/kiosk/modules"), ("GET", "/kiosk/giphy/status"), ("GET", "/kiosk/familylink/status"),
    ("GET", "/kiosk/familysafety/status"), ("GET", "/kiosk/steam/status"),
    ("POST", "/kiosk/steam/login/start"), ("POST", "/kiosk/steam/login/poll"),
    ("GET", "/kiosk/database"), ("POST", "/kiosk/database/update"),
}


# The kiosk's address answers to these only, with or without a code (ADR-0079).
KIOSK = {(method, path) for method, path in OPEN if not path.startswith("/admin/")}


def is_open(method: str, path: str) -> bool:
    return (method, path) in OPEN


def require_code(request: Request, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    """On every route of the backend (app/main.py)."""
    screens.check(request, db, KIOSK)
    if is_open(request.method, request.scope["route"].path):
        return
    if admin_code.is_on(db) and not admin_code.knows(db, request.cookies.get(COOKIE)):
        raise HTTPException(status_code=401, detail="Admin asks for its code.", headers=coded("code_needed"))


class LockOut(BaseModel):
    enabled: bool
    unlocked: bool
    wait_seconds: int


class Code(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class NewCode(Code):
    current: str | None = Field(default=None, pattern=r"^[0-9]{6}$")


def _give_cookie(request: Request, response: Response, value: str) -> None:
    # HttpOnly: no page can read it. Strict: no other website can use it.
    response.set_cookie(
        COOKIE, value, max_age=int(admin_code.KEEP.total_seconds()), httponly=True, samesite="strict",
        secure=request.url.scheme == "https",
    )


def _check(db: Session, code: str) -> None:
    try:
        right = admin_code.is_right(db, code)
    except admin_code.TooManyTries as exc:
        raise HTTPException(status_code=429, detail="Too many wrong codes.", headers=coded("code_wait")) from exc
    if not right:
        raise HTTPException(status_code=403, detail="Wrong code.", headers=coded("code_wrong"))


@router.get("", response_model=LockOut)
def read_lock(request: Request, response: Response, db: Session = Depends(get_db)) -> LockOut:  # noqa: B008
    on = admin_code.is_on(db)
    value = request.cookies.get(COOKIE)
    known = on and admin_code.knows(db, value)
    if known:
        admin_code.seen(db, value)
        _give_cookie(request, response, value)
    return LockOut(enabled=on, unlocked=known or not on, wait_seconds=admin_code.wait_seconds(db))


@router.post("/open", status_code=204)
def open_lock(body: Code, request: Request, response: Response, db: Session = Depends(get_db)) -> None:  # noqa: B008
    if admin_code.is_on(db):
        _check(db, body.code)
        _give_cookie(request, response, admin_code.remember_device(db))


@router.put("", status_code=204)
def set_code(body: NewCode, request: Request, response: Response, db: Session = Depends(get_db)) -> None:  # noqa: B008
    if admin_code.too_easy(body.code):
        raise HTTPException(status_code=422, detail="Too easy to guess.", headers=coded("code_easy"))
    if admin_code.is_on(db):
        _check(db, body.current or "")
    try:
        admin_code.set_code(db, body.code)
    except SecretStorageError as exc:
        logger.error("%s: the code of Admin was not kept", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    _give_cookie(request, response, admin_code.remember_device(db))


@router.post("/off", status_code=204)
def switch_off(body: Code, response: Response, db: Session = Depends(get_db)) -> None:  # noqa: B008
    if admin_code.is_on(db):
        _check(db, body.code)
        admin_code.switch_off(db)
    response.delete_cookie(COOKIE)
