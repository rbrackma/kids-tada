"""Kiosk-facing document endpoints (ADR-0032).

These sit in front of the classify module so the kiosk only ever talks to its own
backend — the module's URL is not something a browser on the LAN should need to know.
A child sees only their own documents, and the one thing they can do is file one under
a subject from the module's fixed list.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.documents import (
    DocumentRefusedError,
    ProviderUnavailableError,
    award_filing_coin,
    file_document,
    list_documents,
    provider_enabled,
    trash_document,
)

router = APIRouter(tags=["documents"])


class DocumentOut(BaseModel):
    id: str
    scanned_at: datetime
    # What the system thinks it is; None when nothing scored (the child picks from scratch).
    proposal_subject: str | None
    confidence: float
    # Runners-up, best first: what to offer a child who disagrees with the proposal.
    alternatives: list[str]
    doc_type: str | None
    # A few words of what the sheet is about ("équation", "triangle"); empty when there are none.
    hints: list[str]


class FolderOut(BaseModel):
    name: str
    # The built-in subject the folder holds, so the kiosk can tell which course it is (and
    # colour it) without the module knowing anything about colours. None when it holds none.
    subject: str | None


class DocumentsOut(BaseModel):
    # False when no module is configured at all — the kiosk hides the whole strip
    # rather than showing an empty one.
    enabled: bool
    # False when a module is configured but unreachable; the kiosk keeps its cached
    # copy with a staleness badge instead of a hard error (ADR-0021).
    available: bool
    subjects: list[str]
    # The same names with what each holds. Absent entries (an older module) just mean no colour.
    folders: list[FolderOut]
    items: list[DocumentOut]


class FileDocumentIn(BaseModel):
    subject: str


class TrashDocumentOut(BaseModel):
    id: str


class FileDocumentOut(BaseModel):
    subject: str
    accepted_proposal: bool
    # Coins paid for this filing: the configured amount for a school course, else 0 (ADR-0041).
    coins_awarded: int
    # The child's balance and today's totals afterwards, so the kiosk shows the true figure
    # whether or not a coin was paid.
    balance: int
    coins_gained_today: int
    coins_lost_today: int


def _unknown_child(child_id: str) -> bool:
    return all(c.id != child_id for c in settings.children)


def _empty(*, enabled: bool, available: bool) -> DocumentsOut:
    return DocumentsOut(enabled=enabled, available=available, subjects=[], folders=[], items=[])


@router.get("/children/{child_id}/documents", response_model=DocumentsOut)
def list_child_documents(child_id: str) -> DocumentsOut:
    if _unknown_child(child_id):
        raise HTTPException(status_code=404, detail="Unknown child")

    if not provider_enabled():
        return _empty(enabled=False, available=False)

    try:
        view = list_documents(child_id)
    except ProviderUnavailableError:
        # Deliberately not a 5xx: the kiosk polls this every minute and an unreachable
        # module is an expected, recoverable state, not a failure a child should see.
        return _empty(enabled=True, available=False)

    return DocumentsOut(
        enabled=True,
        available=True,
        subjects=view.subjects,
        folders=[FolderOut(**vars(folder)) for folder in view.folders],
        items=[DocumentOut(**vars(item)) for item in view.items],
    )


@router.post("/children/{child_id}/documents/{doc_id}/file", response_model=FileDocumentOut)
def file_child_document(
    child_id: str,
    doc_id: str,
    body: FileDocumentIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> FileDocumentOut:
    if _unknown_child(child_id):
        raise HTTPException(status_code=404, detail="Unknown child")
    if not provider_enabled():
        raise HTTPException(status_code=404, detail="Documents are not enabled")

    try:
        filed = file_document(child_id, doc_id, body.subject)
    except DocumentRefusedError as exc:
        # 403 someone else's · 404 no such document · 409 already filed · 410 the file has
        # gone · 422 not a subject it can be filed under — passed on as the module said.
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=503, detail="Documents module unavailable") from exc

    coins_awarded, balance, gained, lost = award_filing_coin(db, child_id, doc_id, filed)
    return FileDocumentOut(
        subject=filed.subject,
        accepted_proposal=filed.accepted_proposal,
        coins_awarded=coins_awarded,
        balance=balance,
        coins_gained_today=gained,
        coins_lost_today=lost,
    )


@router.post("/children/{child_id}/documents/{doc_id}/trash", response_model=TrashDocumentOut)
def trash_child_document(child_id: str, doc_id: str) -> TrashDocumentOut:
    """A child deletes one of their own waiting documents (ADR-0040).

    It goes to the module's trash and a parent can restore it from Admin; nothing is erased
    here. Only a *waiting* document can be deleted from the kiosk.
    """
    if _unknown_child(child_id):
        raise HTTPException(status_code=404, detail="Unknown child")
    if not provider_enabled():
        raise HTTPException(status_code=404, detail="Documents are not enabled")

    try:
        trash_document(child_id, doc_id)
    except DocumentRefusedError as exc:
        # 403 someone else's · 404 no such document · 409 already filed or deleted · 410 the
        # file has gone — passed on as the module said, like filing.
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=503, detail="Documents module unavailable") from exc

    return TrashDocumentOut(id=doc_id)
