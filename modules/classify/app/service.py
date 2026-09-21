"""Find new scans, classify them, and file one when a child accepts a proposal.

Nothing here decides *for* the household: a scan is only ever moved on an explicit
accept, and only into `<scans>/<child>/<subject>/`.

A delete is never a delete: the file moves to a hidden `.trash` folder and stays there,
restorable, until it is old enough to be erased (ADR-0040). Erasing an aged-out trash
entry is the only place in this module a file is destroyed.
"""

import hashlib
import logging
import os
import re
import shutil
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import courses
from .children import ChildrenSource
from .classifier import (
    NEEDS_CHILD,
    NEEDS_REVIEW,
    NEEDS_SUBJECT,
    NO_TEXT,
    READY,
    Classification,
    classify,
)
from .db import (
    FILED,
    GONE,
    PENDING,
    TRASHED,
    CourseOverrides,
    Document,
    DocumentHint,
    RuleOverrides,
    Store,
)
from .extract import extract_text
from .rules import RulesError, RuleSet, default_rules, rules_from_data
from .settings import Settings
from .textnorm import normalize

log = logging.getLogger(__name__)

# Something a child can always pick, so a document that fits no subject is never stuck.
OTHER = "Autre"

# Deleted scans wait here, at the top of the scans share: outside every child's folder, so the
# sync engine never uploads it and the storage observer never lists it (both look only inside a
# child's folder), and hidden, so this module's own scan pass and a person browsing the share
# leave it alone. Each one gets a folder `<UTC time>_<document id>/` holding the file.
TRASH_DIR = ".trash"
_TRASH_STAMP = "%Y%m%dT%H%M%SZ"
_TRASH_ENTRY = re.compile(r"^(\d{8}T\d{6}Z)_([0-9a-f]{16})$")

_UNSAFE_IN_FOLDER_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ServiceError(Exception):
    """Base for things the API turns into a clean error response."""


class DocumentNotFound(ServiceError):
    pass


class NotThisChildsDocument(ServiceError):
    pass


class UnknownSubject(ServiceError):
    pass


class UnknownChild(ServiceError):
    pass


class NotPending(ServiceError):
    pass


class FileMissing(ServiceError):
    pass


class NotTrashed(ServiceError):
    """Asked to restore something that is not in the trash."""


class InvalidCourseMap(ServiceError):
    """A mapping edit that names something that does not exist or cannot be a folder."""


@dataclass
class CourseView:
    """What Admin needs to show and edit one child's subject → folder mapping."""

    folders: list[str]
    suggested: dict[str, list[str]]
    # The parent's stored choice per subject; absent means "use the suggestion".
    overrides: dict[str, list[str]]
    effective: dict[str, list[str]]


@dataclass
class FolderInfo:
    """One place a document can be filed, and what it is."""

    name: str
    # The built-in subject the folder holds ("Allemand" for `deutsch-plank`); None when it
    # holds none, as with `Autre` or a folder no subject maps to.
    subject: str | None
    # A school course, rather than paperwork or "other".
    course: bool


@dataclass
class ReclassifyReport:
    checked: int = 0
    # How many now have a different child or subject than before.
    changed: int = 0


@dataclass
class ScanReport:
    new: int = 0
    reclassified: int = 0
    gone: int = 0


def _parse_trash_stamp(text: str) -> datetime:
    """A trash folder's timestamp as a naive UTC time, like every other time stored here."""
    return datetime.strptime(text, _TRASH_STAMP).replace(tzinfo=UTC).replace(tzinfo=None)


def document_id(filename: str) -> str:
    return hashlib.sha1(filename.encode("utf-8")).hexdigest()[:16]


def _status_for(child_id: str | None, subject: str | None) -> str:
    if child_id and subject:
        return READY
    if child_id:
        return NEEDS_SUBJECT
    if subject:
        return NEEDS_CHILD
    return NEEDS_REVIEW


def filing_subjects(rules: RuleSet) -> list[str]:
    """Every subject a document may be filed under: the rules' own, plus 'Autre'."""
    return [c.name for c in rules.subjects] + [OTHER]


def safe_folder_name(name: str, fallback: str) -> str:
    """`name` as a single, harmless path component, or `fallback` (also cleaned) if nothing is left."""

    def clean(value: str) -> str:
        return _UNSAFE_IN_FOLDER_NAME.sub("", value).strip(" .")

    return clean(name) or clean(fallback) or "inconnu"


class DocumentService:
    def __init__(self, settings: Settings, store: Store, children: ChildrenSource) -> None:
        self._settings = settings
        self._store = store
        self._children = children
        # What the children looked like the last time pending documents were classified,
        # so a change (the backend finally answering, a rename) re-classifies them.
        self._classified_with: tuple | None = None
        # A background scan and a child's accept must not interleave: a scan that listed
        # the folder just before a file was moved would otherwise resurrect it as a
        # phantom pending document, or overwrite "filed" with "gone".
        self._lock = threading.Lock()

    def rules(self) -> RuleSet:
        """The built-in rules with the household's edits and the children applied.

        Stored edits that no longer validate (say, a later version dropped something they
        rely on) must not stop documents being found: fall back to the built-in words and
        say so, rather than taking the whole service down over a rules edit.
        """
        children = self._children.get()
        try:
            return rules_from_data(self.overrides(), children, source="stored rules")
        except RulesError as exc:
            log.error("Ignoring the stored rules, using the built-in ones: %s", exc)
            return default_rules(children)

    # -- the household's rule edits -------------------------------------------------

    def overrides(self) -> dict:
        with self._store.session() as db:
            row = db.get(RuleOverrides, 1)
            return dict(row.data) if row else {}

    def save_overrides(self, data: dict) -> ReclassifyReport:
        """Store `data` after checking it produces valid rules, and apply it at once.

        Applying means re-classifying what is still waiting: a parent who has just fixed a
        rule expects to see the effect, and a proposal that is now wrong should not stay on
        a child's screen. Filed documents are history and are left alone.
        """
        rules_from_data(data, self._children.get(), source="rules")  # raises RulesError
        with self._store.session() as db:
            row = db.get(RuleOverrides, 1)
            if row is None:
                row = RuleOverrides(id=1)
                db.add(row)
            row.data = data
            row.updated_at = datetime.now(UTC).replace(tzinfo=None)
            db.commit()
        return self.reclassify_pending()

    def clear_overrides(self) -> ReclassifyReport:
        with self._store.session() as db:
            row = db.get(RuleOverrides, 1)
            if row is not None:
                db.delete(row)
                db.commit()
        return self.reclassify_pending()

    # -- the child's course folders (ADR-0039) ---------------------------------------

    def _child_dir(self, child_id: str) -> Path:
        name = safe_folder_name(self._children.name_of(child_id), child_id)
        return self._settings.scan_dir / name

    def _course_folders(self, child_id: str) -> list[str]:
        return courses.list_folders(self._child_dir(child_id), self._settings.course_ignore)

    def course_overrides(self) -> dict:
        """The parent's stored mapping edits, `{child_id: {subject: [folder, ...]}}`."""
        with self._store.session() as db:
            row = db.get(CourseOverrides, 1)
            return dict(row.data) if row else {}

    def course_view(self, child_id: str, rules: RuleSet | None = None) -> CourseView:
        """One child's folders on disk, the suggested mapping, the edits, and what is in force."""
        rules = self.rules() if rules is None else rules
        subjects = [c.name for c in rules.subjects]
        folders = self._course_folders(child_id)
        overrides = self.course_overrides().get(child_id, {})
        return CourseView(
            folders=folders,
            suggested=courses.suggest(subjects, folders),
            overrides={k: list(v) for k, v in overrides.items()},
            effective=courses.effective_map(subjects, folders, overrides),
        )

    def filing_targets(self, child_id: str | None) -> list[str]:
        """What a child may file a document under.

        The built-in subjects (ADR-0032) — or, with course folders on, the folders that
        really exist for this child plus `Autre`. It is read from disk on every call, so
        what is offered is what is there now; and it is the *only* list a filing is checked
        against, which is what keeps a subject from ever being used as a path fragment.
        """
        if not self._settings.course_folders or child_id is None:
            return filing_subjects(self.rules())
        if child_id not in {c.id for c in self._children.get()}:
            return [OTHER]
        folders = self._course_folders(child_id)
        if all(normalize(f) != normalize(OTHER) for f in folders):
            folders.append(OTHER)
        return folders

    def save_course_overrides(self, data: dict) -> ReclassifyReport:
        """Store the parent's mapping edits after checking them, and apply them at once."""
        self._check_course_overrides(data)
        with self._store.session() as db:
            row = db.get(CourseOverrides, 1)
            if row is None:
                row = CourseOverrides(id=1)
                db.add(row)
            row.data = data
            row.updated_at = datetime.now(UTC).replace(tzinfo=None)
            db.commit()
        return self.reclassify_pending()

    def clear_course_overrides(self) -> ReclassifyReport:
        with self._store.session() as db:
            row = db.get(CourseOverrides, 1)
            if row is not None:
                db.delete(row)
                db.commit()
        return self.reclassify_pending()

    def _check_course_overrides(self, data: dict) -> None:
        children = {c.id for c in self._children.get()}
        subjects = {c.name for c in self.rules().subjects}
        for child_id, mapping in data.items():
            if child_id not in children:
                raise InvalidCourseMap(f"{child_id!r} is not a known child")
            for subject, folders in mapping.items():
                if subject not in subjects:
                    raise InvalidCourseMap(f"{subject!r} is not a subject")
                for folder in folders:
                    # Only ever compared against a listing, but a name that could not be a
                    # single folder is refused here so a bad edit says so rather than idling.
                    if (
                        not folder
                        or folder != folder.strip()
                        or folder.startswith(".")
                        or len(folder) > 100
                        or _UNSAFE_IN_FOLDER_NAME.search(folder)
                    ):
                        raise InvalidCourseMap(f"{folder!r} cannot be a folder name")

    def reclassify_pending(self) -> ReclassifyReport:
        with self._lock:
            rules = self.rules()
            wall = datetime.now(UTC).replace(tzinfo=None)
            report = ReclassifyReport()
            with self._store.session() as db:
                for row in db.query(Document).filter(Document.state == PENDING).all():
                    path = self._settings.scan_dir / row.filename
                    if not path.is_file():
                        continue  # the next scan pass marks it gone
                    before = (row.child_id, row.subject)
                    self._apply(db, row, self._classify(path, rules), wall, rules)
                    report.checked += 1
                    if (row.child_id, row.subject) != before:
                        report.changed += 1
                db.commit()
            # What the children look like has not changed, but the rules have: remember that
            # these documents are current so the next scan pass does not redo the work.
            self._classified_with = self._signature(rules)
            return report

    # -- the parent's view ----------------------------------------------------------

    def recent(self, limit: int = 50) -> list[Document]:
        """Newest documents of any state, with everything the parent needs to judge them."""
        with self._store.session() as db:
            return db.query(Document).order_by(Document.scanned_at.desc()).limit(limit).all()

    # -- discovering --------------------------------------------------------------

    def scan_once(self, now: datetime | None = None) -> ScanReport:
        with self._lock:
            return self._scan_locked(now)

    def _scan_locked(self, now: datetime | None) -> ScanReport:
        rules = self.rules()
        signature = self._signature(rules)
        children_changed = signature != self._classified_with
        report = ScanReport()
        wall = now or datetime.now(UTC).replace(tzinfo=None)

        on_disk = self._pdfs_on_disk()
        with self._store.session() as db:
            known = {d.filename: d for d in db.query(Document).all()}

            for name, path in on_disk.items():
                row = known.get(name)
                if row is None or row.state != PENDING:
                    # New, or a filed/gone document put back in the folder: decide afresh.
                    self._upsert(db, name, path, rules, wall)
                    report.new += 1
                elif children_changed:
                    self._apply(db, row, self._classify(path, rules), wall, rules)
                    report.reclassified += 1

            for name, row in known.items():
                if row.state == PENDING and name not in on_disk:
                    row.state = GONE
                    report.gone += 1
            self._purge_locked(db, wall)
            db.commit()

        self._classified_with = signature
        if report.new or report.gone:
            log.info(
                "Scan pass: %d new, %d re-classified, %d gone",
                report.new,
                report.reclassified,
                report.gone,
            )
        return report

    def _pdfs_on_disk(self) -> dict[str, Path]:
        found = {}
        cutoff = time.time() - self._settings.min_file_age
        try:
            entries = list(self._settings.scan_dir.glob("*.pdf"))
        except OSError as exc:
            log.warning("Cannot read %s: %s", self._settings.scan_dir, exc)
            return {}
        for path in entries:
            if path.name.startswith(".") or not path.is_file():
                continue  # dot-files are the scan module's half-written work
            try:
                if path.stat().st_mtime > cutoff:
                    continue
            except OSError:
                continue
            found[path.name] = path
        return found

    def _classify(self, path: Path, rules: RuleSet) -> Classification:
        return classify(extract_text(path), rules)

    def _upsert(self, db, name: str, path: Path, rules: RuleSet, now: datetime) -> None:
        result = self._classify(path, rules)
        row = db.get(Document, document_id(name))
        if row is None:
            row = Document(
                id=document_id(name),
                filename=name,
                scanned_at=datetime.fromtimestamp(path.stat().st_mtime, UTC).replace(tzinfo=None),
            )
            db.add(row)
        row.state = PENDING
        row.filed_subject = row.filed_path = row.filed_at = None
        row.child_manual = False  # a document put back in the folder is decided afresh
        self._apply(db, row, result, now, rules)

    def _signature(self, rules: RuleSet) -> tuple:
        """Everything a stored proposal depends on besides the document's own text.

        When it changes, the documents still waiting are re-classified: a new child name, or
        (with course folders) a folder that appeared, was renamed or was removed, or a
        mapping edit — a stored proposal must never name a folder that is not there.
        """
        children = tuple((c.id, c.names) for c in rules.children)
        if not self._settings.course_folders:
            return (children,)
        folders = tuple((c.id, tuple(self._course_folders(c.id))) for c in rules.children)
        return (children, folders, repr(sorted(self.course_overrides().items())))

    def _apply(
        self, db, row: Document, result: Classification, now: datetime, rules: RuleSet
    ) -> None:
        # A child a parent set by hand from Admin is not the guess's to overwrite — it
        # stays until the document leaves the folder and comes back (see `_upsert`).
        if row.child_manual:
            child_id = row.child_id
        else:
            child_id = result.child.child_id if result.child else None
        subject = result.subject.name if result.subject else None
        alternatives = [a.name for a in result.alternatives]
        if self._settings.course_folders and child_id:
            # The classifier said what the document is about; the child's own folders say
            # where that goes (ADR-0039). Without a child there are no folders to name yet.
            subject, alternatives = courses.to_folders(
                subject, alternatives, self.course_view(child_id, rules).effective
            )
        row.status = NO_TEXT if result.status == NO_TEXT else _status_for(child_id, subject)
        row.child_id = child_id
        row.subject = subject
        row.confidence = result.confidence
        row.doc_type = result.doc_type.name if result.doc_type else None
        row.alternatives = alternatives
        row.reasons = result.reasons
        row.text_chars = result.text_chars
        row.classified_at = now
        # Merged, not added: a re-classification replaces what the last one found.
        db.merge(DocumentHint(id=row.id, topics=list(result.topics)))

    # -- reading ------------------------------------------------------------------

    def pending(self, child_id: str | None = None) -> list[Document]:
        with self._store.session() as db:
            query = db.query(Document).filter(Document.state == PENDING)
            if child_id is not None:
                query = query.filter(Document.child_id == child_id)
            return query.order_by(Document.scanned_at.desc()).all()

    def hints(self, doc_ids: list[str]) -> dict[str, list[str]]:
        """The topic words stored for these documents; a document with none is simply absent."""
        if not doc_ids:
            return {}
        with self._store.session() as db:
            rows = db.query(DocumentHint).filter(DocumentHint.id.in_(doc_ids)).all()
            return {row.id: list(row.topics) for row in rows if row.topics}

    def filing_folders(self, child_id: str | None) -> list[FolderInfo]:
        """What a child may file under (`filing_targets`), with what each one *is*.

        For every target: the built-in subject it holds, if any, and whether that is a school
        course. This is a fact about the folder; what it is worth is not this module's to say
        (a kiosk may pay a coin for a course and nothing for the rest, ADR-0041). `Autre`, a
        folder no subject maps to, and paperwork such as `Administratif` are not courses.
        """
        rules = self.rules()
        by_name = {c.name: c for c in rules.subjects}
        targets = self.filing_targets(child_id)
        if self._settings.course_folders and child_id in {c.id for c in self._children.get()}:
            held: dict[str, list[str]] = {}
            for subject, folders in self.course_view(child_id, rules).effective.items():
                for folder in folders:
                    held.setdefault(folder, []).append(subject)
        else:
            held = {target: [target] for target in targets if target in by_name}
        infos = []
        for name in targets:
            subjects = held.get(name, [])
            courses_held = [s for s in subjects if by_name[s].course]
            first = (courses_held or subjects or [None])[0]
            infos.append(FolderInfo(name=name, subject=first, course=bool(courses_held)))
        return infos

    # -- a parent's correction ------------------------------------------------------

    def set_child(self, doc_id: str, child_id: str | None) -> Document:
        """Assign (or clear) a pending document's child by hand, overriding the guess.

        For when the classifier picked the wrong child, or none at all, and the kiosk
        gives nobody a way to fix that: only the child a document is assigned to ever
        sees it there. The assignment sticks — a later rule change or reclassify leaves
        it alone (see `_apply`) — until the document leaves the scans folder and comes
        back, which starts it over as if newly scanned.
        """
        if child_id is not None and child_id not in {c.id for c in self._children.get()}:
            raise UnknownChild(child_id)

        with self._lock, self._store.session() as db:
            row = db.get(Document, doc_id)
            if row is None:
                raise DocumentNotFound(doc_id)
            if row.state != PENDING:
                raise NotPending(doc_id)

            row.child_id = child_id
            row.child_manual = True
            path = self._settings.scan_dir / row.filename
            if self._settings.course_folders and path.is_file():
                # The proposal is now a folder of *this* child's, which the classifier's
                # subject alone cannot give: classify the text again with the child in place.
                rules = self.rules()
                wall = datetime.now(UTC).replace(tzinfo=None)
                self._apply(db, row, self._classify(path, rules), wall, rules)
            elif row.status != NO_TEXT:
                row.status = _status_for(child_id, row.subject)
            db.commit()
            return row

    # -- filing -------------------------------------------------------------------

    def file(self, doc_id: str, child_id: str, subject: str) -> Document:
        """Move a pending document to <scans>/<child>/<subject>/ on a child's say-so.

        The child and subject are checked against what the module knows, never trusted
        as path fragments: the subject must be one of the fixed list, and the child must
        be the one the document was assigned to.
        """
        course_mode = self._settings.course_folders
        if not course_mode and subject not in filing_subjects(self.rules()):
            raise UnknownSubject(subject)

        with self._lock, self._store.session() as db:
            row = db.get(Document, doc_id)
            if row is None:
                raise DocumentNotFound(doc_id)
            if row.child_id != child_id:
                raise NotThisChildsDocument(doc_id)
            if row.state != PENDING:
                raise NotPending(doc_id)

            source = self._settings.scan_dir / row.filename
            if not source.is_file():
                raise FileMissing(row.filename)

            if course_mode:
                folder = self._course_target(child_id, subject)
            else:
                folder = (
                    self._settings.scan_dir
                    / safe_folder_name(self._children.name_of(child_id), child_id)
                    / safe_folder_name(subject, OTHER)
                )
                self._make_folders(folder)
            target = self._unused(folder / row.filename)
            # Same volume, so this is a rename, not a copy: the file is never in two places
            # and never half-written at the destination.
            os.replace(source, target)

            row.state = FILED
            row.filed_subject = subject
            row.filed_path = target.relative_to(self._settings.scan_dir).as_posix()
            row.filed_at = datetime.now(UTC).replace(tzinfo=None)
            db.commit()
            log.info("Filed %s under %s (proposed: %s)", row.filename, row.filed_path, row.subject)
            return row

    # -- the trash (ADR-0040) -----------------------------------------------------------

    def trash(self, doc_id: str, child_id: str) -> Document:
        """A child deletes one of their own *waiting* scans: it moves to the trash.

        The same guards as filing, and no more: the document must be the asking child's and
        must still be waiting. A filed document is in a folder that is synced to OneDrive, so
        taking it out is a parent's decision, not something to leave a tap away from a child.
        """
        with self._lock, self._store.session() as db:
            row = db.get(Document, doc_id)
            if row is None:
                raise DocumentNotFound(doc_id)
            if row.child_id != child_id:
                raise NotThisChildsDocument(doc_id)
            if row.state != PENDING:
                raise NotPending(doc_id)
            source = self._settings.scan_dir / row.filename
            if not source.is_file():
                raise FileMissing(row.filename)
            self._move_to_trash(row, source)
            db.commit()
            return row

    def trash_any(self, doc_id: str) -> Document:
        """A parent deletes a scan that is waiting *or already filed*: it moves to the trash.

        A filed one is taken out of the child's folder, so the sync engine removes it from
        their OneDrive as well — into OneDrive's own recycle bin, while this trash keeps the
        original. Restoring puts it back, and the sync uploads it again.
        """
        with self._lock, self._store.session() as db:
            row = db.get(Document, doc_id)
            if row is None:
                raise DocumentNotFound(doc_id)
            if row.state == PENDING:
                source = self._settings.scan_dir / row.filename
            elif row.state == FILED and row.filed_path:
                source = self._inside_scan_dir(row.filed_path)
            else:
                raise NotPending(doc_id)
            if not source.is_file():
                raise FileMissing(row.filename)
            self._move_to_trash(row, source)
            db.commit()
            return row

    def restore(self, doc_id: str) -> Document:
        """Put a trashed scan back exactly where it came from (a parent's action).

        A waiting one returns to the top of the share and is waiting again; a filed one returns
        to the folder it was filed into — re-created if it has gone — and is filed again.
        """
        with self._lock, self._store.session() as db:
            row = db.get(Document, doc_id)
            if row is None:
                raise DocumentNotFound(doc_id)
            if row.state != TRASHED:
                raise NotTrashed(doc_id)
            entry = self._trash_entry(doc_id)
            files = [p for p in entry.iterdir() if p.is_file()] if entry else []
            if not files:
                raise FileMissing(row.filename)
            trashed = files[0]
            if row.filed_path:
                folder = self._inside_scan_dir(row.filed_path).parent
                new_state = FILED
            else:
                folder = self._settings.scan_dir
                new_state = PENDING
            self._make_folders(folder)
            target = self._unused(folder / trashed.name)
            os.replace(trashed, target)
            entry.rmdir()
            if new_state == FILED:
                row.filed_path = target.relative_to(self._settings.scan_dir).as_posix()
            row.state = new_state
            db.commit()
            log.info("Restored %s from the trash to %s", row.filename, target)
            return row

    def trashed_at(self, doc_id: str) -> datetime | None:
        """When a document went into the trash (UTC, naive), read from its trash folder's name."""
        entry = self._trash_entry(doc_id)
        if entry is None:
            return None
        return _parse_trash_stamp(_TRASH_ENTRY.match(entry.name).group(1))

    def purge_at(self, trashed_at: datetime) -> datetime | None:
        """When a trashed document will be erased for good, or None if the trash is kept forever."""
        days = self._settings.trash_days
        return trashed_at + timedelta(days=days) if days > 0 else None

    def _trash_root(self) -> Path:
        return self._settings.scan_dir / TRASH_DIR

    def _trash_entries(self) -> list[tuple[Path, datetime, str]]:
        """Every well-formed trash folder as (path, when trashed, document id).

        Only names of exactly the form `<UTC time>_<16 hex digits>` that are real folders count:
        anything else in there — a stray file, a link, a hand-made folder — is left alone, and is
        never something this module will erase.
        """
        found = []
        try:
            entries = list(self._trash_root().iterdir())
        except OSError:
            return found
        for entry in entries:
            match = _TRASH_ENTRY.match(entry.name)
            if not match or entry.is_symlink() or not entry.is_dir():
                continue
            try:
                stamp = _parse_trash_stamp(match.group(1))
            except ValueError:
                continue
            found.append((entry, stamp, match.group(2)))
        return found

    def _trash_entry(self, doc_id: str) -> Path | None:
        return next((path for path, _, found in self._trash_entries() if found == doc_id), None)

    def _inside_scan_dir(self, relative: str) -> Path:
        """A path stored in the database, checked to be inside the scans share before it is used."""
        base = self._settings.scan_dir.resolve()
        path = (self._settings.scan_dir / relative).resolve()
        if path == base or not path.is_relative_to(base):
            raise FileMissing(relative)
        return path

    def _move_to_trash(self, row: Document, source: Path) -> None:
        stamp = datetime.now(UTC).strftime(_TRASH_STAMP)
        folder = self._trash_root() / f"{stamp}_{row.id}"
        self._make_folders(folder)
        # One rename on one volume, like filing: the file is never in two places.
        os.replace(source, self._unused(folder / source.name))
        row.state = TRASHED
        log.info("Trashed %s (was %s)", row.filename, row.filed_path or "waiting")

    def _purge_locked(self, db, now: datetime) -> None:
        """Erase what has been in the trash longer than `trash_days` — the only erasing there is."""
        days = self._settings.trash_days
        if days <= 0:
            return
        cutoff = now - timedelta(days=days)
        for entry, stamp, doc_id in self._trash_entries():
            if stamp > cutoff:
                continue
            try:
                shutil.rmtree(entry)
            except OSError as exc:
                log.warning("Could not erase %s from the trash: %s", entry.name, exc)
                continue
            row = db.get(Document, doc_id)
            if row is not None and row.state == TRASHED:
                row.state = GONE
            log.info("Erased %s from the trash (older than %d days)", entry.name, days)

    def _course_target(self, child_id: str, subject: str) -> Path:
        """The folder to file into, with course folders on — or `UnknownSubject`.

        `subject` must be exactly a name from a fresh listing of this child's folders (or
        `Autre`), so it can only ever be one real folder's name, never a path. The folder is
        then checked once more as it is used: one that was renamed, removed or swapped for a
        link since it was offered is refused, not recreated. `Autre` is the only folder this
        ever creates.
        """
        if subject not in self.filing_targets(child_id):
            raise UnknownSubject(subject)
        folder = self._child_dir(child_id) / subject
        if folder.is_symlink():
            raise UnknownSubject(subject)
        if folder.exists():
            if not folder.is_dir():
                raise UnknownSubject(subject)
        elif normalize(subject) == normalize(OTHER):
            self._make_folders(folder)
        else:
            raise UnknownSubject(subject)
        return folder

    def _make_folders(self, folder: Path) -> None:
        """Create `folder` and any missing parents below the scans folder, shareable.

        Each *new* level is made group-writable and, if configured, handed to the
        household's account; folders that already exist are left exactly as they are.
        """
        missing = []
        for candidate in (folder, *folder.parents):
            if candidate == self._settings.scan_dir or candidate.exists():
                break
            missing.append(candidate)
        for level in reversed(missing):
            level.mkdir(exist_ok=True)
            level.chmod(0o775)
            uid, gid = self._settings.output_uid, self._settings.output_gid
            if uid is not None or gid is not None:
                os.chown(level, -1 if uid is None else uid, -1 if gid is None else gid)

    @staticmethod
    def _unused(path: Path) -> Path:
        candidate, n = path, 2
        while candidate.exists():
            candidate = path.with_name(f"{path.stem}-{n}{path.suffix}")
            n += 1
        return candidate
