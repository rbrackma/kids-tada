"""The school logins, entered in Admin (ADR-0071). They go in and never come out: no answer
carries a username or a password."""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.config import PronoteChildConfig
from app.db.secret_store import SecretStorageError, ensure_key
from app.db.session import get_db
from app.services import logins
from app.services.pause import pause
from app.services.pronote_client import CredentialsRefusedError, create_client
from app.services.sync import forget_client

logger = logging.getLogger("uvicorn.error")

# Schools lock an account after several wrong passwords. For all children together: an id can be made up.
TRIES_PER_MINUTE = 5

router = APIRouter(prefix="/admin/logins", tags=["admin"])


class LoginIn(BaseModel):
    url: str = Field(max_length=500)
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=500, repr=False)
    type_user: Literal["eleve", "responsable"] = "eleve"

    @field_validator("url")
    @classmethod
    def _https(cls, value: str) -> str:
        # The password follows this address, so never over plain http.
        value = value.strip()
        if not value.startswith("https://"):
            raise ValueError("must start with https://")
        return value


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
    child = PronoteChildConfig(id=child_id, name=child_id, **body.model_dump())
    try:
        create_client(child.url, child.username, child.password, child.type_user)
    except CredentialsRefusedError as exc:
        raise HTTPException(422, {"code": "refused", "message": str(exc)}) from exc
    except Exception as exc:
        logger.warning("Pronote: could not try the login of %s: %s", child_id, type(exc).__name__)
        message = f"{type(exc).__name__}: {exc}"
        raise HTTPException(502, {"code": "unreachable", "message": message}) from exc
    logins.save(db, child)
    pause.forget()
    forget_client(child_id)


@router.delete("/{child_id}", status_code=204)
def disconnect(child_id: str, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    logins.disconnect(db, child_id)
    pause.forget()
    forget_client(child_id)
