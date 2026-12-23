"""Pulling homework from Pronote and pushing completions back.

Conflict policy is kiosk-wins, and it hinges on `Homework.push_pending`:

* A kiosk tick sets `done` + `push_pending`, then tries to push immediately.
* A pull adopts Pronote's state for any item that is *not* `push_pending`, so
  a change made on the Pronote website still reaches the kiosk.
* For an item that *is* `push_pending`, the local value wins and is re-pushed
  instead of being overwritten. That is the only real conflict case.

An immediate push that fails is not an error the child should see — the item
stays `push_pending` and the next scheduled sync retries it.
"""

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.clock import now_utc, today_local
from app.core.config import PronoteChildConfig, settings
from app.models import Grade, Homework, Lesson, SchoolYear, Subject, SyncState
from app.services import logins
from app.services.pronote_client import create_client

logger = logging.getLogger("uvicorn.error")

# Used only when Pronote reports no colour of its own for a subject.
_FALLBACK_COLORS = [
    "#4285f4",
    "#f6bf26",
    "#33b679",
    "#e67c73",
    "#8e24aa",
    "#f4511e",
    "#039be5",
    "#7986cb",
]

# One live pronotepy client per child. Logging in walks the whole ENT/SAML
# chain, which is far too slow to redo on every kiosk tick.
_clients: dict[str, object] = {}


@dataclass
class SyncResult:
    child_id: str
    pulled: int
    created: int
    updated: int
    pushed: int
    removed: int
    school_class: str
    lessons_synced: int = 0
    grades_synced: int = 0


# A bare URL typed into a homework description. Pronote strips the HTML, so an
# anchor's href is gone by the time the text reaches us -- what survives is a
# URL the teacher pasted as text. Trailing punctuation is trimmed afterwards.
_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_URL_TRAILING = ".,;:!?)]}»"
# Enough to signal "several links" on the kiosk without letting a pasted
# reading list bloat the row.
MAX_LINKS = 10


def extract_links(item) -> list[str]:
    """External web links on one Pronote homework item, deduplicated, in order.

    Two sources: attachments of the *link* kind (`type == 0`), and URLs typed
    into the description. File attachments are left out on purpose -- their
    URL is tied to the current Pronote session and is not an external site.
    """
    found: list[str] = []
    try:
        files = list(getattr(item, "files", None) or [])
    except Exception:  # noqa: BLE001 - a broken attachment list must not fail the sync
        logger.warning("Pronote: could not read attachments for a homework item")
        files = []
    for attachment in files:
        if getattr(attachment, "type", None) != 0:
            continue
        url = (getattr(attachment, "url", "") or "").strip()
        if url.lower().startswith(("http://", "https://")):
            found.append(url)
    for match in _URL_RE.findall(getattr(item, "description", "") or ""):
        found.append(match.rstrip(_URL_TRAILING))

    unique: list[str] = []
    for url in found:
        if url not in unique:
            unique.append(url)
    return unique[:MAX_LINKS]


def stable_id(child_id: str, due: date, subject: str, description: str) -> str:
    """A homework key that survives across sessions.

    Pronote's own homework id is session-scoped — the same item comes back
    under a different `N` after every login — so it can only be used for
    `set_done` within the session that produced it, never as a stored key.
    Hashing the fields that actually identify the item gives us a stable one.

    Subject + date is not enough on its own (a teacher can set two pieces of
    homework in the same subject for the same day), so the description is part
    of the key. The cost is that editing the text produces a new row; the
    prune at the end of each sync clears the superseded one.
    """
    raw = f"{child_id}|{due.isoformat()}|{subject}|{description}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def lesson_stable_id(
    child_id: str, start: datetime, end: datetime, subject: str, room: str, teacher: str
) -> str:
    """A lesson key that keeps an unchanged period stable across syncs.

    Nothing here needs to survive a session the way homework's id does — a
    lesson is never written back to — but a stable id still keeps the kiosk's
    rendering from churning on every poll for periods that did not change.

    Start + subject alone is not enough: a class split into groups can have
    two lessons of the *same* subject starting at the *same* time in
    different rooms with different teachers (seen in real Pronote data), so
    room and teacher are part of the key — the same reason homework's key
    includes the description rather than stopping at subject + date.
    """
    raw = f"{child_id}|{start.isoformat()}|{end.isoformat()}|{subject}|{room}|{teacher}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def grade_stable_id(
    child_id: str, subject: str, day: date, grade_value: float, out_of: float, comment: str
) -> str:
    """A grade key that survives across sessions, the same content-hash shape
    as `lesson_stable_id` — a grade has no upstream id worth trusting either,
    and this is also what lets the backend recognise "already acknowledged"
    by id even after the grade ages out of this module's own table (a period
    change reinserts a fresh window)."""
    raw = f"{child_id}|{day.isoformat()}|{subject}|{grade_value}|{out_of}|{comment}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _parse_grade_value(raw: str | None) -> float | None:
    """Pronote grades are French-locale strings, and not always numeric at all
    ("Absent", "Dispensé", "Non noté" all come back as `note`/`bareme`). A
    value that cannot be scored cannot be compared against the admin's
    threshold, so it is simply not something this sync can use."""
    if raw is None:
        return None
    try:
        return float(raw.strip().replace(",", "."))
    except (ValueError, AttributeError):
        return None


def get_client(child: PronoteChildConfig, *, force_new: bool = False):
    if force_new:
        _clients.pop(child.id, None)
    client = _clients.get(child.id)
    if client is None:
        logger.info("Pronote: logging in for child %s", child.id)
        client = create_client(child.url, child.username, child.password, child.type_user)
        _clients[child.id] = client
    return client


def forget_client(child_id: str) -> None:
    _clients.pop(child_id, None)


def _ensure_school_year(db: Session, start_day: date) -> SchoolYear:
    label = f"{start_day.year}-{start_day.year + 1}"
    year = db.query(SchoolYear).filter_by(label=label).one_or_none()
    if year is None:
        year = SchoolYear(
            label=label,
            starts_on=start_day,
            ends_on=date(start_day.year + 1, 8, 31),
            is_active=True,
        )
        db.add(year)
        db.flush()
        # Exactly one year is the active one; adopting a new year retires the rest.
        db.query(SchoolYear).filter(SchoolYear.id != year.id).update({"is_active": False})
    return year


def _ensure_subject(db: Session, year: SchoolYear, name: str, pronote_color: str | None) -> Subject:
    subject = db.query(Subject).filter_by(school_year_id=year.id, name=name).one_or_none()
    if subject is None:
        count = db.query(Subject).filter_by(school_year_id=year.id).count()
        subject = Subject(
            school_year_id=year.id,
            name=name,
            display_name="",
            color=pronote_color or _FALLBACK_COLORS[count % len(_FALLBACK_COLORS)],
        )
        db.add(subject)
        db.flush()
    return subject


def _push(client, remote_homework, done: bool) -> None:
    remote_homework.set_done(done)


def _sync_lessons(
    db: Session,
    client,
    child: PronoteChildConfig,
    year: SchoolYear,
    window_start: date,
    window_end: date,
) -> int:
    """Replace this child's synced timetable window wholesale (ADR-0026).

    Unlike homework, a lesson carries no local state that could have
    diverged, so there is nothing to reconcile row by row — delete the window,
    reinsert what Pronote reports now. A fetch failure here is swallowed by
    the caller and leaves the previous window untouched, the same "keep the
    cached copy" policy the kiosk itself uses for an unreachable module.
    """
    remote_lessons = client.lessons(window_start, window_end)

    db.query(Lesson).filter(
        Lesson.child_id == child.id,
        Lesson.day >= window_start,
        Lesson.day <= window_end,
    ).delete(synchronize_session=False)

    def _subject_name(lesson) -> str:
        return lesson.subject.name if lesson.subject else (lesson.memo or "Cours")

    # A room or teacher change publishes the *old* slot as a separate,
    # canceled lesson alongside the new one, same subject and time — not a
    # real cancellation, just Pronote's way of reporting the change. Left
    # alone, both survive dedup (room/teacher differ) and the kiosk shows the
    # same subject twice in one slot. A canceled slot only earns its
    # strikethrough chip when nothing live has taken its place.
    live_slots = {
        (lesson.start, lesson.end, _subject_name(lesson))
        for lesson in remote_lessons
        if lesson.start is not None
        and lesson.end is not None
        and not getattr(lesson, "canceled", False)
    }

    count = 0
    seen_ids: set[str] = set()
    for lesson in remote_lessons:
        if lesson.start is None or lesson.end is None:
            continue
        subject_name = _subject_name(lesson)
        canceled = bool(getattr(lesson, "canceled", False))
        if canceled and (lesson.start, lesson.end, subject_name) in live_slots:
            continue
        room = getattr(lesson, "classroom", None) or ""
        teacher = getattr(lesson, "teacher_name", None) or ""
        key = lesson_stable_id(child.id, lesson.start, lesson.end, subject_name, room, teacher)
        if key in seen_ids:
            # Genuinely identical on every field that makes up the key —
            # Pronote reporting the same period twice is not something a
            # dropped kiosk tick should follow from, so skip rather than crash.
            continue
        seen_ids.add(key)

        subject = _ensure_subject(
            db, year, subject_name, getattr(lesson, "background_color", None)
        )
        db.add(
            Lesson(
                id=key,
                child_id=child.id,
                subject_id=subject.id,
                day=lesson.start.date(),
                start=lesson.start,
                end=lesson.end,
                room=room,
                teacher=teacher,
                canceled=canceled,
            )
        )
        count += 1
    db.flush()
    return count


def _sync_grades(db: Session, client, child: PronoteChildConfig, year: SchoolYear) -> int:
    """Replace this child's grades wholesale from "Mes notes" for the current
    period (ADR-0028). Same reasoning as `_sync_lessons`: a grade has no local
    state that could have diverged, so there is nothing to reconcile row by
    row — delete what is here, reinsert what Pronote reports now.
    """
    remote_grades = client.current_period.grades

    db.query(Grade).filter(Grade.child_id == child.id).delete(synchronize_session=False)

    count = 0
    for grade in remote_grades:
        grade_value = _parse_grade_value(getattr(grade, "grade", None))
        out_of = _parse_grade_value(getattr(grade, "out_of", None))
        if grade_value is None or out_of is None or out_of <= 0:
            # Not a scoreable grade ("Absent", "Dispensé", a missing bareme…) —
            # nothing the admin's threshold could ever compare against.
            continue

        subject_name = grade.subject.name if grade.subject else (grade.comment or "Matière")
        comment = getattr(grade, "comment", None) or ""
        key = grade_stable_id(child.id, subject_name, grade.date, grade_value, out_of, comment)

        # A Grade's subject carries no colour of its own (unlike a lesson or
        # homework item) — `_ensure_subject` reuses the shared Subject row's
        # existing colour, or assigns a fallback the first time this subject
        # is ever seen from any of the three syncs.
        subject = _ensure_subject(db, year, subject_name, None)
        db.add(
            Grade(
                id=key,
                child_id=child.id,
                subject_id=subject.id,
                grade_value=grade_value,
                out_of=out_of,
                date=grade.date,
                comment=comment,
            )
        )
        count += 1
    db.flush()
    return count


def sync_child(db: Session, child: PronoteChildConfig, *, today: date | None = None) -> SyncResult:
    """Pull the configured window of homework for one child and reconcile it."""
    today = today or today_local()
    state = db.get(SyncState, child.id) or SyncState(child_id=child.id)
    state.last_run_at = now_utc()
    db.add(state)

    window_start = today - timedelta(days=settings.pronote_lookback_days)
    window_end = today + timedelta(days=settings.pronote_lookahead_days)

    try:
        client = get_client(child)
        try:
            remote_items = client.homework(window_start, window_end)
        except Exception:  # noqa: BLE001 - any failure here is worth one clean retry
            # Most likely an expired session — one clean retry with a fresh login.
            logger.warning("Pronote: homework fetch failed for %s, re-logging in", child.id)
            client = get_client(child, force_new=True)
            remote_items = client.homework(window_start, window_end)

        year = _ensure_school_year(db, client.start_day)
        state.school_class = client.info.class_name or ""

        created = updated = pushed = 0
        now = now_utc()

        for item in remote_items:
            subject = _ensure_subject(
                db, year, item.subject.name, getattr(item, "background_color", None)
            )
            key = stable_id(child.id, item.date, item.subject.name, item.description or "")
            row = db.get(Homework, key)

            if row is None:
                db.add(
                    Homework(
                        id=key,
                        child_id=child.id,
                        school_year_id=year.id,
                        subject_id=subject.id,
                        description=item.description or "",
                        links=extract_links(item),
                        due_date=item.date,
                        done=item.done,
                        remote_done=item.done,
                        push_pending=False,
                        completed_at=now if item.done else None,
                        last_seen_at=now,
                    )
                )
                created += 1
                continue

            row.school_year_id = year.id
            row.subject_id = subject.id
            row.description = item.description or ""
            row.links = extract_links(item)
            row.due_date = item.date
            row.last_seen_at = now

            if row.push_pending:
                # Local change wins and gets re-pushed (kiosk-wins).
                if item.done != row.done:
                    _push(client, item, row.done)
                    pushed += 1
                row.remote_done = row.done
                row.push_pending = False
            elif item.done != row.done:
                # No pending local edit, so Pronote's state is the newer truth.
                row.done = item.done
                row.completed_at = now if item.done else None
                updated += 1
            row.remote_done = item.done if not row.push_pending else row.done

        # The prune below runs as raw SQL, so the rows touched above must reach
        # the database first — otherwise their new last_seen_at is still
        # invisible to it and every row looks stale.
        db.flush()

        # Anything inside the synced window that this run did not see is gone
        # upstream (withdrawn by a teacher, or superseded by an edit that
        # changed its key). A row with an unpushed local tick is kept, so a
        # pending completion is never silently dropped.
        stale = db.query(Homework).filter(
            Homework.child_id == child.id,
            Homework.due_date >= window_start,
            Homework.due_date <= window_end,
            Homework.last_seen_at < now,
            Homework.push_pending.is_(False),
        )
        removed = stale.count()
        stale.delete(synchronize_session=False)

        try:
            # A SAVEPOINT, not the outer transaction: a failure here must only
            # undo the lesson delete/reinsert, never the homework changes
            # already flushed above — otherwise a lesson-sync error would
            # silently take homework's own successful sync down with it.
            with db.begin_nested():
                lessons_synced = _sync_lessons(db, client, child, year, window_start, window_end)
        except Exception:  # noqa: BLE001 - a lesson-fetch failure must not fail homework's sync
            logger.warning(
                "Pronote: timetable sync failed for %s, keeping the previous window", child.id
            )
            lessons_synced = 0

        try:
            # Its own savepoint too, for the same reason as lessons above: a
            # grades-fetch failure must only undo the grades delete/reinsert,
            # never homework's or the timetable's own already-flushed result.
            with db.begin_nested():
                grades_synced = _sync_grades(db, client, child, year)
        except Exception:  # noqa: BLE001 - a grades-fetch failure must not fail the rest of the sync
            logger.warning(
                "Pronote: grades sync failed for %s, keeping the previous set", child.id
            )
            grades_synced = 0

        state.status = "ok"
        state.detail = ""
        state.last_success_at = now
        db.commit()
        return SyncResult(
            child_id=child.id,
            pulled=len(remote_items),
            created=created,
            updated=updated,
            pushed=pushed,
            removed=removed,
            lessons_synced=lessons_synced,
            grades_synced=grades_synced,
            school_class=state.school_class,
        )
    except Exception as exc:
        state.status = "error"
        state.detail = f"{type(exc).__name__}: {exc}"
        db.commit()
        logger.exception("Pronote sync failed for child %s", child.id)
        raise


def push_completion(db: Session, row: Homework) -> bool:
    """Try to write one local completion back to Pronote straight away.

    Returns whether the push landed. A False here is not fatal: the row keeps
    `push_pending` and the next scheduled sync retries it.
    """
    child = logins.child(db, row.child_id)
    if child is None:
        return False

    try:
        client = get_client(child)
        # Re-fetch to get an `N` valid for *this* session, then match on our own
        # stable key — the upstream id from the last sync is already dead.
        remote_items = client.homework(row.due_date, row.due_date)
        target = next(
            (
                h
                for h in remote_items
                if stable_id(child.id, h.date, h.subject.name, h.description or "") == row.id
            ),
            None,
        )
        if target is None:
            return False
        _push(client, target, row.done)
    except Exception:  # noqa: BLE001 - a failed push just stays queued
        logger.warning("Pronote: immediate push failed for %s, leaving it pending", row.id)
        return False

    row.remote_done = row.done
    row.push_pending = False
    db.commit()
    return True


def sync_all(db: Session) -> list[SyncResult]:
    results = []
    for child in logins.children(db):
        try:
            results.append(sync_child(db, child))
        except Exception:  # noqa: BLE001 - one child must not stop the others
            logger.warning("Pronote: skipping child %s after a failed sync", child.id)
            continue  # the failure is already recorded on the child's SyncState
    return results
