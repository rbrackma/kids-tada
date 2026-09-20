"""Find new scans, classify them, and file one when a child accepts a proposal.

Nothing here decides *for* the household: a scan is only ever moved on an explicit
accept, and only into `<scans>/<child>/<subject>/`.
"""

import hashlib
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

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
from .db import FILED, GONE, PENDING, Document, RuleOverrides, Store
from .extract import extract_text
from .rules import RulesError, RuleSet, default_rules, rules_from_data
from .settings import Settings

log = logging.getLogger(__name__)

# Something a child can always pick, so a document that fits no subject is never stuck.
OTHER = "Autre"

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
                    self._apply(row, self._classify(path, rules), wall)
                    report.checked += 1
                    if (row.child_id, row.subject) != before:
                        report.changed += 1
                db.commit()
            # What the children look like has not changed, but the rules have: remember that
            # these documents are current so the next scan pass does not redo the work.
            self._classified_with = tuple((c.id, c.names) for c in rules.children)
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
        signature = tuple((c.id, c.names) for c in rules.children)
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
                    self._apply(row, self._classify(path, rules), wall)
                    report.reclassified += 1

            for name, row in known.items():
                if row.state == PENDING and name not in on_disk:
                    row.state = GONE
                    report.gone += 1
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
        self._apply(row, result, now)

    @staticmethod
    def _apply(row: Document, result: Classification, now: datetime) -> None:
        # A child a parent set by hand from Admin is not the guess's to overwrite — it
        # stays until the document leaves the folder and comes back (see `_upsert`).
        if row.child_manual:
            child_id = row.child_id
        else:
            child_id = result.child.child_id if result.child else None
        subject = result.subject.name if result.subject else None
        row.status = NO_TEXT if result.status == NO_TEXT else _status_for(child_id, subject)
        row.child_id = child_id
        row.subject = subject
        row.confidence = result.confidence
        row.doc_type = result.doc_type.name if result.doc_type else None
        row.alternatives = [a.name for a in result.alternatives]
        row.reasons = result.reasons
        row.text_chars = result.text_chars
        row.classified_at = now

    # -- reading ------------------------------------------------------------------

    def pending(self, child_id: str | None = None) -> list[Document]:
        with self._store.session() as db:
            query = db.query(Document).filter(Document.state == PENDING)
            if child_id is not None:
                query = query.filter(Document.child_id == child_id)
            return query.order_by(Document.scanned_at.desc()).all()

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
            if row.status != NO_TEXT:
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
        if subject not in filing_subjects(self.rules()):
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
