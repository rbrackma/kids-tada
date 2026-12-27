"""Admin-chosen household language (fr/en/de/nl, ADR-0051). The kiosk and Admin
pick it up from GET /config, which both already poll.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.language import LANGUAGES, InvalidLanguageError, get_language, update_language

router = APIRouter(tags=["language"])


class LanguageOut(BaseModel):
    language: str
    languages: list[str]


class LanguageIn(BaseModel):
    language: str


@router.get("/admin/language", response_model=LanguageOut)
def read_language(
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> LanguageOut:
    return LanguageOut(language=get_language(db), languages=list(LANGUAGES))


@router.put("/admin/language", response_model=LanguageOut)
def write_language(
    payload: LanguageIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> LanguageOut:
    try:
        language = update_language(db, payload.language)
    except InvalidLanguageError as exc:
        raise HTTPException(status_code=422, detail=f"Unsupported language: {exc}") from exc
    return LanguageOut(language=language, languages=list(LANGUAGES))
