"""The classify container's HTTP surface.

The kiosk never calls this directly: the backend does, and shows children only what
this returns for their own id. Everything a child can *change* here is a single action —
file one of their own pending documents under one subject from a fixed list.
"""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from . import service as svc
from .db import Document

router = APIRouter()


class Proposal(BaseModel):
    subject: str | None
    confidence: float
    # Runners-up, best first: what to offer a child who disagrees with the proposal.
    alternatives: list[str]


class DocumentOut(BaseModel):
    id: str
    filename: str
    scanned_at: datetime
    child_id: str | None
    # ready | needs_child | needs_subject | needs_review | no_text (see classifier.py)
    status: str
    proposal: Proposal
    doc_type: str | None
    # A few words of the subject's own vocabulary found in the text ("fractions",
    # "équation"), to tell a child what the sheet is about. Empty for paperwork.
    hints: list[str] = []
    # The words behind the proposal. Only sent when asked for: it is for parents tuning
    # the rules, not for a child's screen.
    reasons: list[str] | None = None


class FolderOut(BaseModel):
    name: str
    # The built-in subject the folder holds ("Allemand" for `deutsch-plank`), or None.
    subject: str | None
    # A school course rather than paperwork or "other". A fact about the folder: what it
    # is worth, if anything, is the caller's business.
    course: bool


class SubjectsOut(BaseModel):
    subjects: list[str]
    # The same names, with what each one is. Same order.
    folders: list[FolderOut]


class FileIn(BaseModel):
    child_id: str
    subject: str


class FiledOut(BaseModel):
    id: str
    state: str
    filed_subject: str
    filed_path: str
    accepted_proposal: bool
    # Whether the folder it went into is a school course.
    course: bool


class TrashIn(BaseModel):
    child_id: str


class TrashedOut(BaseModel):
    id: str
    state: str


class ScanOut(BaseModel):
    new: int
    reclassified: int
    gone: int


def _service(request: Request) -> svc.DocumentService:
    return request.app.state.documents


def _to_out(
    request: Request, row: Document, detail: bool, hints: dict[str, list[str]] | None = None
) -> DocumentOut:
    zone = ZoneInfo(request.app.state.settings.timezone)
    return DocumentOut(
        id=row.id,
        filename=row.filename,
        scanned_at=row.scanned_at.replace(tzinfo=UTC).astimezone(zone),
        child_id=row.child_id,
        status=row.status,
        proposal=Proposal(
            subject=row.subject, confidence=round(row.confidence, 2), alternatives=row.alternatives
        ),
        doc_type=row.doc_type,
        hints=(hints or {}).get(row.id, []),
        reasons=row.reasons if detail else None,
    )


def _is_course(service: svc.DocumentService, child_id: str, folder: str) -> bool:
    return any(f.course for f in service.filing_folders(child_id) if f.name == folder)


@router.get("/subjects", response_model=SubjectsOut)
def subjects(
    request: Request,
    child_id: str | None = Query(
        None, description="With course folders on: this child's own folders, not the fixed list"
    ),
) -> SubjectsOut:
    """What a document can be filed under: the fixed list, or (course folders) a child's folders."""
    folders = _service(request).filing_folders(child_id)
    return SubjectsOut(
        subjects=[f.name for f in folders],
        folders=[FolderOut(name=f.name, subject=f.subject, course=f.course) for f in folders],
    )


@router.get("/documents", response_model=list[DocumentOut])
def documents(
    request: Request,
    child_id: str | None = Query(None, description="Only this child's; omit for everyone's"),
    detail: bool = Query(False, description="Include the words behind each proposal"),
) -> list[DocumentOut]:
    """Documents still waiting to be filed, newest first."""
    service = _service(request)
    rows = service.pending(child_id)
    hints = service.hints([row.id for row in rows])
    return [_to_out(request, row, detail, hints) for row in rows]


@router.post("/documents/{doc_id}/file", response_model=FiledOut)
def file_document(doc_id: str, body: FileIn, request: Request) -> FiledOut:
    service = _service(request)
    try:
        row = service.file(doc_id, body.child_id, body.subject)
    except svc.DocumentNotFound:
        raise HTTPException(404, "No such document") from None
    except svc.NotThisChildsDocument:
        raise HTTPException(403, "This document belongs to someone else") from None
    except svc.UnknownSubject:
        raise HTTPException(422, "Not a subject a document can be filed under") from None
    except svc.NotPending:
        raise HTTPException(409, "Already filed") from None
    except svc.FileMissing:
        raise HTTPException(410, "The file is no longer in the folder") from None
    return FiledOut(
        id=row.id,
        state=row.state,
        filed_subject=row.filed_subject,
        filed_path=row.filed_path,
        accepted_proposal=row.filed_subject == row.subject,
        course=_is_course(service, body.child_id, row.filed_subject),
    )


@router.post("/documents/{doc_id}/trash", response_model=TrashedOut)
def trash_document(doc_id: str, body: TrashIn, request: Request) -> TrashedOut:
    """A child deletes one of their own waiting documents: it goes to the trash (ADR-0040).

    Not a delete: it can be restored from Admin until it ages out of the trash.
    """
    try:
        row = _service(request).trash(doc_id, body.child_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "No such document") from None
    except svc.NotThisChildsDocument:
        raise HTTPException(403, "This document belongs to someone else") from None
    except svc.NotPending:
        raise HTTPException(409, "Already filed or deleted") from None
    except svc.FileMissing:
        raise HTTPException(410, "The file is no longer in the folder") from None
    return TrashedOut(id=row.id, state=row.state)


@router.post("/documents/rescan", response_model=ScanOut)
def rescan(request: Request) -> ScanOut:
    """Look at the folder now instead of waiting for the next poll."""
    report = _service(request).scan_once()
    return ScanOut(new=report.new, reclassified=report.reclassified, gone=report.gone)
