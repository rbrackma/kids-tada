"""Watch each child's folder and say what changed in it (ADR-0038).

The sync engine does the two-way work; this only *looks*. Each scan compares a child's folder
with what it looked like last time and records what appeared, changed or went away.

Three rules keep it honest about a folder that another program is busy writing to:

- **A new or changed file is reported only once it has stopped changing** — the same size and
  modification time on two scans in a row — so a file still downloading is not announced half
  done, and one that is rewritten several times is announced once.
- **A removal needs to be seen on two scans too**, so a file replaced by delete-and-rename does
  not flash as removed. A child whose whole folder suddenly looks empty is held for three scans:
  a share that dropped out for a moment is not a mass deletion.
- **The first look is a baseline, not news.** Everything found is recorded as already there, and
  only once the tree has stopped changing, so a folder that is still doing its first sync does
  not announce hundreds of "new" files.
"""

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import and_, or_

from .children import Child, ChildrenSource
from .db import NEW, REMOVED, UPDATED, Baseline, Event, Store, WatchedFile
from .settings import Settings
from .walker import Seen, walk

log = logging.getLogger(__name__)

# How many scans in a row a child's folder must look completely empty, while we know it had
# files, before that is believed.
_EMPTY_SCANS_BEFORE_BELIEVED = 3


@dataclass
class ChildStatus:
    id: str
    name: str
    folder: str
    exists: bool = False
    baselined: bool = False
    truncated: bool = False
    files: int = 0
    scanned_at: datetime | None = None


@dataclass
class ScanReport:
    new: int = 0
    updated: int = 0
    removed: int = 0
    children: int = 0


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class WatchService:
    def __init__(self, settings: Settings, store: Store, children: ChildrenSource) -> None:
        self._settings = settings
        self._store = store
        self._children = children
        # What each scan needs to remember from the one before, so a change is only believed
        # when it has held still. In memory on purpose: after a restart it costs one extra scan.
        self._pending: dict[tuple[str, str], Seen] = {}
        self._gone: set[tuple[str, str]] = set()
        self._baseline_signature: dict[str, tuple] = {}
        self._empty_streak: dict[str, int] = {}
        self._status: dict[str, ChildStatus] = {}
        # A scan started by the poller and one asked for from Admin must not interleave.
        self._lock = threading.Lock()

    def child_dir(self, child: Child) -> Path:
        return self._settings.root / child.folder_name

    # -- scanning ---------------------------------------------------------------------------

    def scan_once(self, now: datetime | None = None) -> ScanReport:
        with self._lock:
            return self._scan_locked(now or _utcnow())

    def _scan_locked(self, now: datetime) -> ScanReport:
        report = ScanReport()
        with self._store.session() as db:
            for child in self._children.get():
                self._scan_child(db, child, now, report)
                report.children += 1
            db.query(Event).filter(
                Event.at < now - timedelta(days=self._settings.keep_days)
            ).delete()
            db.commit()
        if report.new or report.updated or report.removed:
            log.info(
                "Scan pass: %d new, %d updated, %d removed",
                report.new,
                report.updated,
                report.removed,
            )
        return report

    def _scan_child(self, db, child: Child, now: datetime, report: ScanReport) -> None:
        status = self._status.get(child.id) or ChildStatus(child.id, child.name, child.folder_name)
        self._status[child.id] = status
        status.scanned_at = now

        folder = self.child_dir(child)
        status.exists = folder.is_dir()
        if not status.exists:
            return  # not there (yet, or the share is away): change nothing, remove nothing

        current, truncated = walk(folder, self._settings.ignore, self._settings.max_files)
        status.truncated = truncated
        status.baselined = db.get(Baseline, child.id) is not None

        if not status.baselined:
            status.baselined = self._maybe_baseline(db, child, current, now)
            status.files = len(current)
            return

        known = {
            row.rel_path: row for row in db.query(WatchedFile).filter_by(child_id=child.id).all()
        }
        if not current and known:
            streak = self._empty_streak.get(child.id, 0) + 1
            self._empty_streak[child.id] = streak
            if streak < _EMPTY_SCANS_BEFORE_BELIEVED:
                status.files = len(known)
                return
        else:
            self._empty_streak.pop(child.id, None)

        for path, seen in current.items():
            key = (child.id, path)
            self._gone.discard(key)
            row = known.get(path)
            if row and row.size == seen.size and row.mtime_ns == seen.mtime_ns:
                self._pending.pop(key, None)
                continue
            if self._pending.get(key) != seen:
                self._pending[key] = seen  # changed since last look: wait for it to hold still
                continue
            self._pending.pop(key, None)
            kind = NEW if row is None else UPDATED
            if row is None:
                db.add(
                    WatchedFile(
                        child_id=child.id,
                        rel_path=path,
                        size=seen.size,
                        mtime_ns=seen.mtime_ns,
                        first_seen_at=now,
                        last_changed_at=now,
                    )
                )
            else:
                row.size, row.mtime_ns, row.last_changed_at = seen.size, seen.mtime_ns, now
            db.add(Event(child_id=child.id, rel_path=path, kind=kind, size=seen.size, at=now))
            if kind == NEW:
                report.new += 1
            else:
                report.updated += 1

        for key in [k for k in self._pending if k[0] == child.id and k[1] not in current]:
            del self._pending[key]  # vanished before it ever settled

        if not truncated:  # beyond the cap we cannot tell "gone" from "not looked at"
            for path, row in known.items():
                if path in current:
                    continue
                key = (child.id, path)
                if key not in self._gone:
                    self._gone.add(key)  # first time missing: wait for a second scan
                    continue
                self._gone.discard(key)
                db.delete(row)
                db.add(Event(child_id=child.id, rel_path=path, kind=REMOVED, size=None, at=now))
                report.removed += 1

        status.files = (
            len(current)
            if truncated
            else db.query(WatchedFile).filter_by(child_id=child.id).count()
        )

    def _maybe_baseline(self, db, child: Child, current: dict[str, Seen], now: datetime) -> bool:
        """Record what is there as "already seen", once the tree has stopped changing."""
        if not current:
            self._baseline_signature.pop(child.id, None)
            return False
        signature = (
            len(current),
            sum(s.size for s in current.values()),
            max(s.mtime_ns for s in current.values()),
        )
        if self._baseline_signature.get(child.id) != signature:
            self._baseline_signature[child.id] = signature
            return False
        for path, seen in current.items():
            db.add(
                WatchedFile(
                    child_id=child.id,
                    rel_path=path,
                    size=seen.size,
                    mtime_ns=seen.mtime_ns,
                    first_seen_at=now,
                    last_changed_at=now,
                )
            )
        db.add(Baseline(child_id=child.id, baselined_at=now))
        self._baseline_signature.pop(child.id, None)
        return True

    # -- what Admin reads --------------------------------------------------------------------

    def events(
        self,
        child_id: str | None = None,
        kind: str | None = None,
        since: datetime | None = None,
        limit: int = 100,
        before: datetime | None = None,
        before_id: int | None = None,
    ) -> list[Event]:
        """Recent changes, newest first. `since` and `before` are naive UTC times. `before`
        alone: older than that (Admin's history, before today); with `before_id`, the next page
        after the event at that time with that id."""
        with self._store.session() as db:
            query = db.query(Event)
            if child_id is not None:
                query = query.filter(Event.child_id == child_id)
            if kind is not None:
                query = query.filter(Event.kind == kind)
            if since is not None:
                query = query.filter(Event.at >= since)
            if before is not None:
                earlier = Event.at < before
                if before_id is not None:
                    earlier = or_(earlier, and_(Event.at == before, Event.id < before_id))
                query = query.filter(earlier)
            return query.order_by(Event.at.desc(), Event.id.desc()).limit(limit).all()

    def count_events(self, before: datetime, child_id: str | None = None) -> int:
        """How many changes there are from before a time (naive UTC): the size of Admin's history."""
        with self._store.session() as db:
            query = db.query(Event).filter(Event.at < before)
            if child_id is not None:
                query = query.filter(Event.child_id == child_id)
            return query.count()

    def delete_events(
        self, before: datetime | None = None, event_id: int | None = None, child_id: str | None = None,
    ) -> int:
        """Empties Admin's history: one event, or everything before a time (naive UTC). Only the
        note that a file changed goes; the files and what is known of them don't (ADR-0067)."""
        with self._store.session() as db:
            query = db.query(Event)
            if event_id is not None:
                query = query.filter(Event.id == event_id)
            if before is not None:
                query = query.filter(Event.at < before)
            if child_id is not None:
                query = query.filter(Event.child_id == child_id)
            deleted = query.delete()
            db.commit()
            return deleted

    def statuses(self) -> list[ChildStatus]:
        """Each known child, and whether their folder is there and being watched."""
        result = []
        for child in self._children.get():
            status = self._status.get(child.id) or ChildStatus(
                child.id, child.name, child.folder_name, exists=self.child_dir(child).is_dir()
            )
            result.append(status)
        return result
