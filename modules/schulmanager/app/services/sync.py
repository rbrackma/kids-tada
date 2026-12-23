"""Pulling homework, the timetable and grades from Schulmanager Online.

The same shape as the Pronote module's sync, minus the push: Schulmanager has
no "done" state for homework, so a kiosk tick lives only in this module's
database and a pull never overwrites it.

Every response shape here comes from the two community projects named in
`schulmanager_client.py`, not from a real account yet. The parsers are written
to skip an item they do not understand rather than fail the whole sync, and
each of the three reads (homework, timetable, grades) fails on its own: a
school that has the grades module switched off still gets its homework.
"""

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.core.clock import now_utc, today_local
from app.core.config import SchulmanagerChildConfig, settings
from app.models import Grade, Homework, Lesson, SchoolYear, Subject, SyncState
from app.services import logins
from app.services.schulmanager_client import SchulmanagerClient

logger = logging.getLogger("uvicorn.error")

# Schulmanager reports no subject colours, so every subject gets one of these
# on first sight; a parent can change it in Admin.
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

# One logged-in client per Schulmanager account, not per child: a parent's
# login sees all of their children, so siblings share it.
_clients: dict[tuple[str, int | None], SchulmanagerClient] = {}


@dataclass
class SyncResult:
    child_id: str
    pulled: int
    created: int
    updated: int
    removed: int
    school_class: str
    lessons_synced: int = 0
    grades_synced: int = 0


_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_URL_TRAILING = ".,;:!?)]}»"
MAX_LINKS = 10
_TAG_RE = re.compile(r"<[^>]+>")


def extract_links(text: str) -> list[str]:
    """Web links typed into a homework text, deduplicated, in order."""
    unique: list[str] = []
    for match in _URL_RE.findall(text or ""):
        url = match.rstrip(_URL_TRAILING)
        if url not in unique:
            unique.append(url)
    return unique[:MAX_LINKS]


def _plain(text) -> str:
    """Homework text may carry HTML from the teacher's editor."""
    return _TAG_RE.sub("", str(text or "")).replace("&nbsp;", " ").strip()


def _hash(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:32]


def homework_stable_id(child_id: str, item: dict) -> str:
    """Schulmanager's own homework id when it has one (a database id, unlike
    Pronote's session-scoped one), salted with the child so twins in one class
    keep separate ticks. Without an id, the content is the key."""
    if item.get("id") is not None:
        return _hash(child_id, "id", item["id"])
    return _hash(
        child_id, item.get("date"), _subject_name(item.get("subject")), item.get("homework")
    )


def lesson_stable_id(
    child_id: str, start: datetime, end: datetime, subject: str, room: str, teacher: str
) -> str:
    """Same key as the Pronote module's: stable for an unchanged period."""
    return _hash(child_id, start.isoformat(), end.isoformat(), subject, room, teacher)


def grade_stable_id(
    child_id: str, subject: str, day: date, grade_value: float, out_of: float, comment: str
) -> str:
    """Same key as the Pronote module's, so the backend's "already
    acknowledged" bookkeeping works the same way."""
    return _hash(child_id, day.isoformat(), subject, grade_value, out_of, comment)


# ── Grades: German grades onto the kiosk's "higher is better" scale ─────────
#
# The kiosk compares grade_value / out_of against the parent's threshold, and
# higher must mean better. A German Note runs the other way (1 is best), so
# every grade is reported on the 0-15 point scale the Oberstufe already uses,
# with the standard table: 1+ = 15, 1 = 14, 1- = 13, 2+ = 12 … 5- = 1, 6 = 0.
# The grade as the school wrote it ("2-") is kept at the front of the comment.

POINTS_OUT_OF = 15.0
_NOTE_RE = re.compile(r"^\s*([1-6](?:[.,]\d+)?)\s*([+-]?)\s*$")


def grade_points(raw, scale: str) -> float | None:
    """A Schulmanager grade value as points (0-15), or None when it is not a
    grade at all ("fehlt", "entschuldigt", an empty cell)."""
    if raw is None:
        return None
    text = str(raw).strip()
    if "~" in text:
        # Seen in the community projects as "0~3+": the part after "~" is what
        # the school shows.
        text = text.split("~")[-1].strip()
    if scale == "punkte":
        try:
            points = float(text.replace(",", "."))
        except ValueError:
            return None
        return points if 0 <= points <= POINTS_OUT_OF else None

    match = _NOTE_RE.match(text)
    if not match:
        return None
    note = float(match.group(1).replace(",", "."))
    tendency = {"+": 1, "-": -1, "": 0}[match.group(2)]
    if note >= 6:
        return 0.0
    # 1 -> 14, 2 -> 11, 3 -> 8, 4 -> 5, 5 -> 2 (and linear in between for 2,5).
    points = 17 - 3 * note + tendency
    return max(0.0, min(POINTS_OUT_OF, round(points, 2)))


# ── Helpers ──────────────────────────────────────────────────────────────────


def get_client(child: SchulmanagerChildConfig, *, force_new: bool = False) -> SchulmanagerClient:
    key = (child.email.casefold(), child.institution_id)
    if force_new:
        _clients.pop(key, None)
    client = _clients.get(key)
    if client is None:
        logger.info("Schulmanager: logging in for child %s", child.id)
        client = SchulmanagerClient(
            child.email,
            child.password,
            child.institution_id,
            base_url=settings.schulmanager_base_url,
        )
        client.login()
        _clients[key] = client
    return client


def forget_client(email: str, institution_id: int | None) -> None:
    _clients.pop((email.casefold(), institution_id), None)


def school_year_bounds(today: date) -> tuple[date, date]:
    """1 August to 31 July: close enough for every German Land, and only used
    to label the year and to ask for that year's grades."""
    start_year = today.year if today.month >= 8 else today.year - 1
    return date(start_year, 8, 1), date(start_year + 1, 7, 31)


def _ensure_school_year(db: Session, start_day: date, end_day: date) -> SchoolYear:
    label = f"{start_day.year}-{start_day.year + 1}"
    year = db.query(SchoolYear).filter_by(label=label).one_or_none()
    if year is None:
        year = SchoolYear(label=label, starts_on=start_day, ends_on=end_day, is_active=True)
        db.add(year)
        db.flush()
        db.query(SchoolYear).filter(SchoolYear.id != year.id).update({"is_active": False})
    return year


def _ensure_subject(db: Session, year: SchoolYear, name: str) -> Subject:
    subject = db.query(Subject).filter_by(school_year_id=year.id, name=name).one_or_none()
    if subject is None:
        count = db.query(Subject).filter_by(school_year_id=year.id).count()
        subject = Subject(
            school_year_id=year.id,
            name=name,
            display_name="",
            color=_FALLBACK_COLORS[count % len(_FALLBACK_COLORS)],
        )
        db.add(subject)
        db.flush()
    return subject


def _subject_name(subject, fallback: str = "Fach") -> str:
    """A subject arrives as a plain string (homework) or as an object (lessons,
    exams)."""
    if isinstance(subject, str):
        return subject.strip() or fallback
    if isinstance(subject, dict):
        return str(subject.get("name") or subject.get("abbreviation") or fallback).strip()
    return fallback


def _parse_date(raw) -> date | None:
    if not isinstance(raw, str) or len(raw) < 10:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _parse_time(raw) -> time | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        return time.fromisoformat(raw)
    except ValueError:
        return None


def _student_class(student: dict) -> str:
    klass = student.get("class")
    if isinstance(klass, dict) and klass.get("name"):
        return str(klass["name"])
    return str(student.get("className") or "")


def _raise_if_error(value):
    if isinstance(value, Exception):
        raise value
    return value


# ── Homework ─────────────────────────────────────────────────────────────────


def _sync_homework(
    db: Session,
    child: SchulmanagerChildConfig,
    year: SchoolYear,
    items: list,
    window_start: date,
    window_end: date,
) -> tuple[int, int, int, int]:
    """Upsert the window's homework; returns (pulled, created, updated, removed)."""
    now = now_utc()
    pulled = created = updated = 0
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        due = _parse_date(item.get("date") or item.get("dueDate"))
        if due is None or not (window_start <= due <= window_end):
            continue
        pulled += 1
        subject = _ensure_subject(db, year, _subject_name(item.get("subject")))
        description = _plain(item.get("homework") or item.get("text"))
        key = homework_stable_id(child.id, item)
        row = db.get(Homework, key)
        if row is None:
            done = bool(item.get("completed", False))
            db.add(
                Homework(
                    id=key,
                    child_id=child.id,
                    school_year_id=year.id,
                    subject_id=subject.id,
                    description=description,
                    links=extract_links(description),
                    due_date=due,
                    done=done,
                    completed_at=now if done else None,
                    last_seen_at=now,
                )
            )
            created += 1
            continue
        # The text can be edited by the teacher; the tick is the kiosk's own.
        if (row.description, row.due_date, row.subject_id) != (description, due, subject.id):
            updated += 1
        row.school_year_id = year.id
        row.subject_id = subject.id
        row.description = description
        row.links = extract_links(description)
        row.due_date = due
        row.last_seen_at = now

    db.flush()
    stale = db.query(Homework).filter(
        Homework.child_id == child.id,
        Homework.due_date >= window_start,
        Homework.due_date <= window_end,
        Homework.last_seen_at < now,
    )
    removed = stale.count()
    stale.delete(synchronize_session=False)
    return pulled, created, updated, removed


# ── Timetable ────────────────────────────────────────────────────────────────


def _class_hour_times(class_hours: list, day: date, hour_id) -> tuple[time, time] | None:
    """Start and end of one class hour on one weekday. A school can give a
    period different times per day (``fromByDay``, Sunday first)."""
    js_weekday = (day.weekday() + 1) % 7
    for hour in class_hours if isinstance(class_hours, list) else []:
        if not isinstance(hour, dict) or hour.get("id") != hour_id:
            continue
        start = _parse_time(hour.get("from"))
        end = _parse_time(hour.get("until"))
        by_day_from, by_day_until = hour.get("fromByDay"), hour.get("untilByDay")
        if isinstance(by_day_from, list) and len(by_day_from) == 7:
            start = _parse_time(by_day_from[js_weekday]) or start
        if isinstance(by_day_until, list) and len(by_day_until) == 7:
            end = _parse_time(by_day_until[js_weekday]) or end
        if start and end:
            return start, end
    return None


def _teacher_names(teachers) -> str:
    names = []
    for teacher in teachers if isinstance(teachers, list) else []:
        if isinstance(teacher, dict):
            name = teacher.get("lastname") or teacher.get("abbreviation") or ""
            if name:
                names.append(str(name))
    return ", ".join(names)


def _room_name(room) -> str:
    if isinstance(room, dict):
        return str(room.get("name") or "")
    if isinstance(room, list):
        return ", ".join(str(r.get("name")) for r in room if isinstance(r, dict) and r.get("name"))
    return ""


def _lesson_fields(entry: dict) -> tuple[str, str, str, bool] | None:
    """(subject, room, teacher, canceled) for one get-actual-lessons entry."""
    kind = entry.get("type")
    if kind == "event" and isinstance(entry.get("event"), dict):
        event = entry["event"]
        return (
            str(event.get("text") or "Termin"),
            _room_name(event.get("rooms")),
            _teacher_names(event.get("teachers")),
            False,
        )
    canceled = kind == "cancelledLesson" or bool(entry.get("isCancelled"))
    lesson = entry.get("actualLesson")
    if canceled or not isinstance(lesson, dict):
        originals = entry.get("originalLessons")
        if isinstance(originals, list) and originals and isinstance(originals[0], dict):
            lesson = originals[0]
    if not isinstance(lesson, dict):
        return None
    subject = _subject_name(lesson.get("subject"), str(lesson.get("subjectLabel") or "Unterricht"))
    return subject, _room_name(lesson.get("room")), _teacher_names(lesson.get("teachers")), canceled


def _flatten(entries) -> list[dict]:
    """The lesson list, whether it arrives flat or grouped by day."""
    out: list[dict] = []
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, list):
            out.extend(e for e in entry if isinstance(e, dict))
        elif isinstance(entry, dict) and isinstance(entry.get("lessons"), list):
            day = entry.get("date")
            out.extend({"date": day, **e} for e in entry["lessons"] if isinstance(e, dict))
        elif isinstance(entry, dict):
            out.append(entry)
    return out


def _sync_lessons(
    db: Session,
    child: SchulmanagerChildConfig,
    year: SchoolYear,
    entries,
    class_hours,
    window_start: date,
    window_end: date,
) -> int:
    """Replace the window wholesale, as the Pronote module does (ADR-0026)."""
    db.query(Lesson).filter(
        Lesson.child_id == child.id,
        Lesson.day >= window_start,
        Lesson.day <= window_end,
    ).delete(synchronize_session=False)

    count = 0
    seen: set[str] = set()
    for entry in _flatten(entries):
        day = _parse_date(entry.get("date"))
        hour = entry.get("classHour") if isinstance(entry.get("classHour"), dict) else {}
        times = _class_hour_times(class_hours, day, hour.get("id")) if day else None
        fields = _lesson_fields(entry)
        if day is None or times is None or fields is None:
            continue
        subject_name, room, teacher, canceled = fields
        start, end = datetime.combine(day, times[0]), datetime.combine(day, times[1])
        key = lesson_stable_id(child.id, start, end, subject_name, room, teacher)
        if key in seen:
            continue
        seen.add(key)
        subject = _ensure_subject(db, year, subject_name)
        db.add(
            Lesson(
                id=key,
                child_id=child.id,
                subject_id=subject.id,
                day=day,
                start=start,
                end=end,
                room=room,
                teacher=teacher,
                canceled=canceled,
            )
        )
        count += 1
    db.flush()
    return count


# ── Grades ───────────────────────────────────────────────────────────────────


def _subject_names(subjects) -> dict:
    """Subject id -> name, from the grades module's subject list."""
    if isinstance(subjects, dict):
        subjects = subjects.get("data") or subjects.get("subjects") or []
    return {
        s.get("id"): str(s.get("name") or s.get("abbreviation"))
        for s in (subjects if isinstance(subjects, list) else [])
        if isinstance(s, dict) and (s.get("name") or s.get("abbreviation"))
    }


def _grade_entries(info: dict) -> list[dict]:
    """Every single grade in the grade book: the ones inside grading events
    (a test the whole class sat) and the individual ones. Final grades are a
    summary, not a new grade, and are left out."""
    out: list[dict] = []
    for event in info.get("gradingEvents") or []:
        if not isinstance(event, dict):
            continue
        for grade in event.get("grades") or []:
            if isinstance(grade, dict):
                out.append({**event, **grade})
    individual = info.get("indiviualGrades")  # sic, the API's own spelling
    if individual is None:
        individual = info.get("individualGrades")
    out.extend(g for g in individual or [] if isinstance(g, dict))
    return out


def _sync_grades(
    db: Session, child: SchulmanagerChildConfig, year: SchoolYear, info, subjects
) -> int:
    """Replace the child's grades wholesale (ADR-0028)."""
    if not isinstance(info, dict):
        raise TypeError("unexpected grades answer")
    names = _subject_names(subjects)
    courses = {c.get("id"): c for c in info.get("courses") or [] if isinstance(c, dict)}

    db.query(Grade).filter(Grade.child_id == child.id).delete(synchronize_session=False)

    count = 0
    seen: set[str] = set()
    for entry in _grade_entries(info):
        raw = entry.get("value")
        points = grade_points(raw, child.grade_scale)
        day = _parse_date(entry.get("date"))
        if points is None or day is None:
            continue
        course = courses.get(entry.get("courseId")) or {}
        subject_name = names.get(course.get("subjectId")) or str(course.get("name") or "") or "Fach"
        topic = str(entry.get("topic") or "").strip()
        comment = f"{str(raw).strip()} · {topic}" if topic else str(raw).strip()
        key = grade_stable_id(child.id, subject_name, day, points, POINTS_OUT_OF, comment)
        if key in seen:
            continue
        seen.add(key)
        subject = _ensure_subject(db, year, subject_name)
        db.add(
            Grade(
                id=key,
                child_id=child.id,
                subject_id=subject.id,
                grade_value=points,
                out_of=POINTS_OUT_OF,
                date=day,
                comment=comment,
            )
        )
        count += 1
    db.flush()
    return count


# ── One child ────────────────────────────────────────────────────────────────


def _fetch(child: SchulmanagerChildConfig, window_start, window_end, year_start, year_end):
    client = get_client(child)
    try:
        student = client.find_student(child.student)
        return student, client.fetch(student, window_start, window_end, year_start, year_end)
    except Exception:  # noqa: BLE001 - most likely an expired session: one clean retry
        logger.warning("Schulmanager: fetch failed for %s, logging in again", child.id)
        client = get_client(child, force_new=True)
        student = client.find_student(child.student)
        return student, client.fetch(student, window_start, window_end, year_start, year_end)


def sync_child(
    db: Session, child: SchulmanagerChildConfig, *, today: date | None = None
) -> SyncResult:
    today = today or today_local()
    state = db.get(SyncState, child.id) or SyncState(child_id=child.id)
    state.last_run_at = now_utc()
    db.add(state)

    window_start = today - timedelta(days=settings.schulmanager_lookback_days)
    window_end = today + timedelta(days=settings.schulmanager_lookahead_days)
    year_start, year_end = school_year_bounds(today)

    try:
        student, (homework, lessons, class_hours, grades, subjects) = _fetch(
            child, window_start, window_end, year_start, year_end
        )
        year = _ensure_school_year(db, year_start, year_end)
        state.school_class = _student_class(student)

        # Homework is the one read the sync stands or falls on, like Pronote's.
        pulled, created, updated, removed = _sync_homework(
            db, child, year, _raise_if_error(homework), window_start, window_end
        )

        try:
            with db.begin_nested():
                lessons_synced = _sync_lessons(
                    db,
                    child,
                    year,
                    _raise_if_error(lessons),
                    _raise_if_error(class_hours),
                    window_start,
                    window_end,
                )
        except Exception:  # noqa: BLE001 - a timetable failure must not fail homework
            logger.warning(
                "Schulmanager: timetable sync failed for %s, keeping the previous window", child.id
            )
            lessons_synced = 0

        try:
            with db.begin_nested():
                grades_synced = _sync_grades(
                    db,
                    child,
                    year,
                    _raise_if_error(grades),
                    subjects if not isinstance(subjects, Exception) else [],
                )
        except Exception:  # noqa: BLE001 - grades may simply be switched off at this school
            logger.warning(
                "Schulmanager: grades sync failed for %s, keeping the previous set", child.id
            )
            grades_synced = 0

        state.status = "ok"
        state.detail = ""
        state.last_success_at = now_utc()
        db.commit()
        return SyncResult(
            child_id=child.id,
            pulled=pulled,
            created=created,
            updated=updated,
            removed=removed,
            school_class=state.school_class,
            lessons_synced=lessons_synced,
            grades_synced=grades_synced,
        )
    except Exception as exc:
        db.rollback()
        state = db.get(SyncState, child.id) or SyncState(child_id=child.id)
        state.last_run_at = now_utc()
        state.status = "error"
        state.detail = f"{type(exc).__name__}: {exc}"
        db.add(state)
        db.commit()
        logger.exception("Schulmanager sync failed for child %s", child.id)
        raise


def sync_all(db: Session) -> list[SyncResult]:
    results = []
    for child in logins.children(db):
        try:
            results.append(sync_child(db, child))
        except Exception:  # noqa: BLE001 - one child must not stop the others
            logger.warning("Schulmanager: skipping child %s after a failed sync", child.id)
    return results
