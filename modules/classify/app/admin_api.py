"""The parent-facing side of the classify container (ADR-0034).

Deliberately separate from `api.py`: that is what the kiosk's backend calls, this is what
the Admin app calls, straight from the parent's browser. It edits the rules the classifier
uses and shows what it has done with recent scans and why — nothing here files a document.
"""

from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from . import service as svc
from .db import Document
from .rules import RulesError, describe_subjects
from .taxonomy import DETECTABLE_LANGUAGES

router = APIRouter(prefix="/admin", tags=["admin"])

# Generous for a household, small enough that a mistake cannot fill the database.
MAX_SUBJECTS = 60
MAX_WORDS = 500
MAX_CHILDREN = 20

Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class WordOut(BaseModel):
    word: str
    source: Literal["builtin", "custom"]
    # True for a built-in word a parent has taken out, so it can be shown struck through
    # and brought back.
    removed: bool


class SubjectRulesOut(BaseModel):
    name: str
    builtin: bool
    # Whether the household has changed anything about this subject.
    customised: bool
    language: str | None
    strong: list[WordOut]
    keywords: list[WordOut]


class ChildRulesOut(BaseModel):
    id: str
    # The display name the backend knows; matched automatically, and not editable here.
    name: str
    aliases: list[str]


class RulesOut(BaseModel):
    children: list[ChildRulesOut]
    subjects: list[SubjectRulesOut]
    customised: bool
    # Languages a subject can be tied to (a page mostly in one points at that subject).
    languages: list[str]


class SubjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strong: list[Word] = []
    keywords: list[Word] = []
    remove: list[Word] = []
    language: str | None = None


class ChildIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    names: list[Word]


class RulesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    children: list[ChildIn] = []
    subjects: dict[str, SubjectIn] = {}


class ReclassifyOut(BaseModel):
    checked: int
    changed: int


class SavedRulesOut(BaseModel):
    rules: RulesOut
    reclassified: ReclassifyOut


class AdminDocumentOut(BaseModel):
    id: str
    filename: str
    scanned_at: datetime
    # pending | filed | gone
    state: str
    # ready | needs_child | needs_subject | needs_review | no_text (see classifier.py)
    status: str
    child_id: str | None
    subject: str | None
    confidence: float
    alternatives: list[str]
    doc_type: str | None
    reasons: list[str]
    filed_subject: str | None
    filed_path: str | None
    filed_at: datetime | None


def _service(request: Request) -> svc.DocumentService:
    return request.app.state.documents


def _rules_out(request: Request) -> RulesOut:
    service = _service(request)
    overrides = service.overrides()
    aliases: dict[str, list[str]] = {}
    for entry in overrides.get("children", []):
        aliases.setdefault(entry["id"], []).extend(entry["names"])

    children = []
    for child in request.app.state.children.get():
        own_name = child.names[0]
        children.append(
            ChildRulesOut(
                id=child.id,
                name=own_name,
                aliases=[a for a in aliases.get(child.id, []) if a != own_name],
            )
        )
    return RulesOut(
        children=children,
        subjects=[SubjectRulesOut(**s) for s in describe_subjects(overrides)],
        customised=bool(overrides),
        languages=sorted(DETECTABLE_LANGUAGES),
    )


def _to_data(body: RulesIn) -> dict:
    """The stored shape — the same one a classify.toml has (see rules.py)."""
    if len(body.subjects) > MAX_SUBJECTS or len(body.children) > MAX_CHILDREN:
        raise HTTPException(422, "Too many subjects or children")
    data: dict = {}

    children = [{"id": c.id, "names": c.names} for c in body.children if c.names]
    if children:
        data["children"] = children

    subjects = {}
    for name, entry in body.subjects.items():
        if max(len(entry.strong), len(entry.keywords), len(entry.remove)) > MAX_WORDS:
            raise HTTPException(422, f"Too many words for {name!r}")
        item = {key: value for key, value in entry.model_dump().items() if value}
        if item:  # an untouched subject is not an override
            subjects[name] = item
    if subjects:
        data["subjects"] = subjects
    return data


@router.get("/rules", response_model=RulesOut)
def get_rules(request: Request) -> RulesOut:
    """The rules as they are now: every subject with each word's origin, and each child's aliases."""
    return _rules_out(request)


@router.put("/rules", response_model=SavedRulesOut)
def put_rules(body: RulesIn, request: Request) -> SavedRulesOut:
    """Replace the household's rule edits, then re-classify what is still waiting."""
    try:
        report = _service(request).save_overrides(_to_data(body))
    except RulesError as exc:
        raise HTTPException(422, str(exc)) from None
    return SavedRulesOut(
        rules=_rules_out(request),
        reclassified=ReclassifyOut(checked=report.checked, changed=report.changed),
    )


@router.delete("/rules", response_model=SavedRulesOut)
def reset_rules(request: Request) -> SavedRulesOut:
    """Back to the built-in rules, discarding every edit."""
    report = _service(request).clear_overrides()
    return SavedRulesOut(
        rules=_rules_out(request),
        reclassified=ReclassifyOut(checked=report.checked, changed=report.changed),
    )


@router.get("/documents", response_model=list[AdminDocumentOut])
def recent_documents(
    request: Request, limit: int = Query(30, ge=1, le=200)
) -> list[AdminDocumentOut]:
    """Recent scans of any state, each with the words behind what was decided."""
    zone = ZoneInfo(request.app.state.settings.timezone)

    def local(value: datetime | None) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC).astimezone(zone)

    def out(row: Document) -> AdminDocumentOut:
        return AdminDocumentOut(
            id=row.id,
            filename=row.filename,
            scanned_at=local(row.scanned_at),
            state=row.state,
            status=row.status,
            child_id=row.child_id,
            subject=row.subject,
            confidence=round(row.confidence, 2),
            alternatives=row.alternatives,
            doc_type=row.doc_type,
            reasons=row.reasons,
            filed_subject=row.filed_subject,
            filed_path=row.filed_path,
            filed_at=local(row.filed_at),
        )

    return [out(row) for row in _service(request).recent(limit)]


@router.post("/documents/reclassify", response_model=ReclassifyOut)
def reclassify(request: Request) -> ReclassifyOut:
    """Re-run the current rules over every document still waiting."""
    report = _service(request).reclassify_pending()
    return ReclassifyOut(checked=report.checked, changed=report.changed)
