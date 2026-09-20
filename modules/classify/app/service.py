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
from .classifier import Classification, classify
from .db import FILED, GONE, PENDING, Document, Store
from .extract import extract_text
from .rules import RuleSet, default_rules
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


class NotPending(ServiceError):
    pass


class FileMissing(ServiceError):
    pass


@dataclass
class ScanReport:
    new: int = 0
    reclassified: int = 0
    gone: int = 0


def document_id(filename: str) -> str:
    return hashlib.sha1(filename.encode("utf-8")).hexdigest()[:16]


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
        return default_rules(self._children.get())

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
        self._apply(row, result, now)

    @staticmethod
    def _apply(row: Document, result: Classification, now: datetime) -> None:
        row.status = result.status
        row.child_id = result.child.child_id if result.child else None
        row.subject = result.subject.name if result.subject else None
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
