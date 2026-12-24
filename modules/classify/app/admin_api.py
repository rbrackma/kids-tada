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
from .db import TRASHED, Document
from .rules import RulesError, describe_subjects
from .schema import apply_schema, inspect_schema
from .taxonomy import DETECTABLE_LANGUAGES

router = APIRouter(prefix="/admin", tags=["admin"])

# Generous for a household, small enough that a mistake cannot fill the database.
MAX_SUBJECTS = 60
MAX_WORDS = 500
MAX_CHILDREN = 20

Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Folder = Annotated[str, StringConstraints(min_length=1, max_length=100)]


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
    # A hard rule: every document goes to this child, name-matching skipped entirely.
    # At most one child can have this set.
    forced: bool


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
    forced: bool = False


class ChildAssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # None clears the assignment back to "no child".
    child_id: str | None = None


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


class CourseSubjectOut(BaseModel):
    name: str
    # Folders whose names look like this subject, worked out from what is on disk.
    suggested: list[str]
    # The parent's own choice, or null when the suggestion stands. An empty list is a
    # deliberate "no folder for this subject".
    override: list[str] | None
    # What is actually used: the override if there is one, else the suggestion.
    effective: list[str]


class CourseChildOut(BaseModel):
    id: str
    name: str
    # The folders that exist for this child now — the only places a document can be filed.
    folders: list[str]
    subjects: list[CourseSubjectOut]


class CoursesOut(BaseModel):
    # False when CLASSIFY_COURSE_FOLDERS is off: the mapping is then stored but unused.
    enabled: bool
    ignore: list[str]
    children: list[CourseChildOut]


class CoursesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # {child id: {subject: [folder, ...]}} — only the choices that differ from the suggestion.
    children: dict[str, dict[str, list[Folder]]] = {}


class SavedCoursesOut(BaseModel):
    courses: CoursesOut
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
    # Only for a document in the trash: when it went in, and when it will be erased for good
    # (None if the trash is kept forever). See ADR-0040.
    trashed_at: datetime | None = None
    purge_at: datetime | None = None


def _service(request: Request) -> svc.DocumentService:
    return request.app.state.documents


def _rules_out(request: Request) -> RulesOut:
    service = _service(request)
    overrides = service.overrides()
    aliases: dict[str, list[str]] = {}
    forced_id: str | None = None
    for entry in overrides.get("children", []):
        aliases.setdefault(entry["id"], []).extend(entry.get("names", []))
        if entry.get("forced"):
            forced_id = entry["id"]

    children = []
    for child in request.app.state.children.get():
        own_name = child.names[0]
        children.append(
            ChildRulesOut(
                id=child.id,
                name=own_name,
                aliases=[a for a in aliases.get(child.id, []) if a != own_name],
                forced=child.id == forced_id,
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

    children = []
    for c in body.children:
        if not c.names and not c.forced:
            continue
        entry: dict = {"id": c.id, "names": c.names}
        if c.forced:
            entry["forced"] = True
        children.append(entry)
    if children:
        data["children"] = children

    subjects = {}
    for name, entry in body.subjects.items():
        if max(len(entry.strong), len(entry.keywords), len(entry.remove)) > MAX_WORDS:
            raise HTTPException(422, f"Too many words for {name!r}", headers={"X-Error-Code": "too_many_words"})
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
        raise HTTPException(422, str(exc), headers={"X-Error-Code": exc.code} if exc.code else None) from None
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


def _courses_out(request: Request) -> CoursesOut:
    service = _service(request)
    settings = request.app.state.settings
    rules = service.rules()
    children = []
    for child in request.app.state.children.get():
        view = service.course_view(child.id, rules)
        children.append(
            CourseChildOut(
                id=child.id,
                name=child.names[0],
                folders=view.folders,
                subjects=[
                    CourseSubjectOut(
                        name=subject.name,
                        suggested=view.suggested[subject.name],
                        override=view.overrides.get(subject.name),
                        effective=view.effective[subject.name],
                    )
                    for subject in rules.subjects
                ],
            )
        )
    return CoursesOut(
        enabled=settings.course_folders, ignore=list(settings.course_ignore), children=children
    )


@router.get("/courses", response_model=CoursesOut)
def get_courses(request: Request) -> CoursesOut:
    """Each child's course folders and which subject files into which (ADR-0039)."""
    return _courses_out(request)


@router.put("/courses", response_model=SavedCoursesOut)
def put_courses(body: CoursesIn, request: Request) -> SavedCoursesOut:
    """Replace the parent's mapping edits, then re-propose what is still waiting."""
    data = {child: mapping for child, mapping in body.children.items() if mapping}
    if len(data) > MAX_CHILDREN or any(len(m) > MAX_SUBJECTS for m in data.values()):
        raise HTTPException(422, "Too many children or subjects")
    try:
        report = _service(request).save_course_overrides(data)
    except svc.InvalidCourseMap as exc:
        raise HTTPException(422, str(exc)) from None
    return SavedCoursesOut(
        courses=_courses_out(request),
        reclassified=ReclassifyOut(checked=report.checked, changed=report.changed),
    )


@router.delete("/courses", response_model=SavedCoursesOut)
def reset_courses(request: Request) -> SavedCoursesOut:
    """Back to the suggestions, discarding every edit."""
    report = _service(request).clear_course_overrides()
    return SavedCoursesOut(
        courses=_courses_out(request),
        reclassified=ReclassifyOut(checked=report.checked, changed=report.changed),
    )


def _document_out(
    row: Document, zone: ZoneInfo, service: svc.DocumentService | None = None
) -> AdminDocumentOut:
    def local(value: datetime | None) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC).astimezone(zone)

    trashed = service.trashed_at(row.id) if service and row.state == TRASHED else None
    purge = service.purge_at(trashed) if service and trashed else None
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
        trashed_at=local(trashed),
        purge_at=local(purge),
    )


@router.get("/documents", response_model=list[AdminDocumentOut])
def recent_documents(
    request: Request, limit: int = Query(30, ge=1, le=200)
) -> list[AdminDocumentOut]:
    """Recent scans of any state, each with the words behind what was decided."""
    zone = ZoneInfo(request.app.state.settings.timezone)
    service = _service(request)
    return [_document_out(row, zone, service) for row in service.recent(limit)]


@router.post("/documents/reclassify", response_model=ReclassifyOut)
def reclassify(request: Request) -> ReclassifyOut:
    """Re-run the current rules over every document still waiting."""
    report = _service(request).reclassify_pending()
    return ReclassifyOut(checked=report.checked, changed=report.changed)


@router.post("/documents/{doc_id}/child", response_model=AdminDocumentOut)
def assign_child(doc_id: str, body: ChildAssignIn, request: Request) -> AdminDocumentOut:
    """Say by hand which child a pending document is for — or that it is nobody's.

    For when the classifier guessed wrong, or could not decide: the kiosk only ever
    shows a document to the child it is already assigned to, so that is otherwise
    stuck. The document must still be pending; a filed or gone one is history.
    """
    try:
        row = _service(request).set_child(doc_id, body.child_id)
    except svc.UnknownChild:
        raise HTTPException(422, f"{body.child_id!r} is not a known child") from None
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found") from None
    except svc.NotPending:
        raise HTTPException(409, "Only a pending document can be reassigned") from None
    return _document_out(row, ZoneInfo(request.app.state.settings.timezone))


@router.post("/documents/{doc_id}/trash", response_model=AdminDocumentOut)
def trash_document(doc_id: str, request: Request) -> AdminDocumentOut:
    """Delete a scan — waiting or already filed — into the trash (ADR-0040).

    A filed one leaves the child's folder, so the sync engine removes it from their OneDrive
    too (into OneDrive's recycle bin). Nothing is erased: restore brings it back.
    """
    service = _service(request)
    try:
        row = service.trash_any(doc_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found") from None
    except svc.NotPending:
        raise HTTPException(409, "Only a waiting or a filed document can be deleted") from None
    except svc.FileMissing:
        raise HTTPException(410, "The file is no longer where it should be", headers={"X-Error-Code": "file_gone"}) from None
    return _document_out(row, ZoneInfo(request.app.state.settings.timezone), service)


@router.post("/documents/{doc_id}/restore", response_model=AdminDocumentOut)
def restore_document(doc_id: str, request: Request) -> AdminDocumentOut:
    """Put a document from the trash back where it was."""
    service = _service(request)
    try:
        row = service.restore(doc_id)
    except svc.DocumentNotFound:
        raise HTTPException(404, "Document not found") from None
    except svc.NotTrashed:
        raise HTTPException(409, "That document is not in the trash") from None
    except svc.FileMissing:
        raise HTTPException(410, "Nothing left in the trash for that document", headers={"X-Error-Code": "file_gone"}) from None
    return _document_out(row, ZoneInfo(request.app.state.settings.timezone), service)


# --- database schema (ADR-0025) --------------------------------------------------------


class PendingColumnOut(BaseModel):
    table: str
    column: str
    definition: str


class BlockedColumnOut(BaseModel):
    table: str
    column: str
    reason: str


class SchemaStatusOut(BaseModel):
    up_to_date: bool
    pending: list[PendingColumnOut]
    blocked: list[BlockedColumnOut]


class SchemaUpgradeOut(BaseModel):
    applied: list[str]
    up_to_date: bool
    blocked: list[BlockedColumnOut]


@router.get("/schema", response_model=SchemaStatusOut)
def schema_status(request: Request) -> SchemaStatusOut:
    """Whether this module's own database is missing a column the running code declares.

    Its own SQLite database has the same `create_all()` limitation as the backend's (see
    `.schema`): a release that adds a column, as this one does, leaves an existing
    deployment a step behind until this is run.
    """
    pending, blocked = inspect_schema(request.app.state.store.engine)
    return SchemaStatusOut(
        up_to_date=not pending and not blocked,
        pending=[PendingColumnOut(**vars(p)) for p in pending],
        blocked=[BlockedColumnOut(**vars(b)) for b in blocked],
    )


@router.post("/schema/upgrade", response_model=SchemaUpgradeOut)
def upgrade_schema(request: Request) -> SchemaUpgradeOut:
    applied = apply_schema(request.app.state.store.engine)
    pending, blocked = inspect_schema(request.app.state.store.engine)
    return SchemaUpgradeOut(
        applied=applied,
        up_to_date=not pending and not blocked,
        blocked=[BlockedColumnOut(**vars(b)) for b in blocked],
    )
