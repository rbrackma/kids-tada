"""The school logins, entered in Admin (ADR-0071). They go in and never come out: no answer
carries a username or a password."""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import SchulmanagerChildConfig, settings
from app.db.secret_store import SecretStorageError, ensure_key
from app.db.session import get_db
from app.services import logins
from app.services.pause import pause
from app.services.schulmanager_client import SchulmanagerClient, SchulmanagerError
from app.services.sync import forget_client

logger = logging.getLogger("uvicorn.error")

# Schools lock an account after several wrong passwords. For all children together: an id can be made up.
TRIES_PER_MINUTE = 5

router = APIRouter(prefix="/admin/logins", tags=["admin"])


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=500, repr=False)
    grade_scale: Literal["noten", "punkte"] = "noten"
    # Only after a "choose_school" or "choose_student" answer: the id that was picked.
    institution_id: int | None = None
    student: str = ""


@router.get("")
def list_logins(db: Session = Depends(get_db)) -> list[dict]:  # noqa: B008 - FastAPI DI idiom
    return logins.describe(db)


@router.put("/{child_id}", status_code=204)
def connect(
    child_id: str,
    body: LoginIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> None:
    """Tries the login at the school first; one that doesn't work replaces nothing."""
    try:
        ensure_key()
    except SecretStorageError as exc:
        logger.error("%s: the login of %s was not kept", exc, child_id)
        raise HTTPException(500, {"code": "storage", "message": str(exc)}) from exc
    if not pause.allow("login", TRIES_PER_MINUTE):
        logger.warning("Login of %s not tried: %d tries in the last minute", child_id, TRIES_PER_MINUTE)
        raise HTTPException(429, {"code": "wait", "message": "Too many tries: wait a minute"})
    child = SchulmanagerChildConfig(id=child_id, name=child_id, **body.model_dump())
    client = SchulmanagerClient(
        child.email, child.password, child.institution_id, base_url=settings.schulmanager_base_url
    )
    try:
        client.login()
        # Kept by id: a brother or sister added to the login later changes nothing.
        child.student = str(client.find_student(child.student).get("id"))
    except SchulmanagerError as exc:
        # 409: the login is right, there is one more thing to choose.
        status = 409 if exc.options else 502 if exc.code == "unreachable" else 422
        detail = {"code": exc.code, "message": str(exc), "options": exc.options}
        raise HTTPException(status, detail) from exc
    except Exception as exc:
        logger.warning("Schulmanager: could not try the login of %s: %s", child_id, exc)
        message = f"{type(exc).__name__}: {exc}"
        raise HTTPException(502, {"code": "unreachable", "message": message}) from exc
    logins.save(db, child)
    pause.forget()
    forget_client(child.email, child.institution_id)


@router.delete("/{child_id}", status_code=204)
def disconnect(child_id: str, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    logins.disconnect(db, child_id)
    pause.forget()
