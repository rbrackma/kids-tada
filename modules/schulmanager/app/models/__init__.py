"""SQLAlchemy models for the Schulmanager Online homework-provider module.

The same tables as the Pronote module, so the kiosk and Admin see the same
shapes, with one difference: Schulmanager has no "done" state for homework, so
completion is purely local. There is no `remote_done` and no `push_pending` --
there is nothing upstream to push a tick to.
"""

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.secret_store import EncryptedString
from app.db.session import Base


class SchoolYear(Base):
    """One school year, e.g. "2026-2027".

    Created automatically from today's date (a German school year starts in August),
    then renameable by a parent in the admin dashboard. Past years are kept
    (never deleted) so previous homework stays readable.
    """

    __tablename__ = "school_years"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    label: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Subject(Base):
    """A Schulmanager subject (Fach), scoped to a school year.

    `color` is what the kiosk uses to colour-code homework cards. A default is
    assigned on first sight so the kiosk is never left without one; a parent
    can override it in the admin dashboard.
    """

    __tablename__ = "subjects"
    __table_args__ = (UniqueConstraint("school_year_id", "name", name="uq_subject_year_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    school_year_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school_years.id"), nullable=False, index=True
    )
    # Exactly as Schulmanager spells it, e.g. "Mathematik". Used for matching.
    name: Mapped[str] = mapped_column(String, nullable=False)
    # Parent-facing override, e.g. "Histoire-Géo". Falls back to `name` when empty.
    display_name: Mapped[str] = mapped_column(String, nullable=False, default="")
    color: Mapped[str] = mapped_column(String, nullable=False)


class Homework(Base):
    """One homework item pulled from Schulmanager.

    `id` is Schulmanager's own identifier, so a re-sync updates in place rather
    than duplicating.
    """

    __tablename__ = "homework"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    school_year_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school_years.id"), nullable=False, index=True
    )
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.id"), nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # External web links the teacher attached or typed into the description, so
    # the kiosk can flag "there is something to open online" (a video, a page).
    # Nullable so an existing deployment's table can gain the column in place.
    links: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    # The only truth there is: Schulmanager has nothing to write it back to.
    done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Last pull that still returned this item, so items withdrawn by a teacher
    # can be recognised instead of lingering forever.
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class SyncState(Base):
    """Last sync outcome per child, surfaced in the admin dashboard."""

    __tablename__ = "sync_state"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    # Schulmanager's own label for the child's class, e.g. "7b".
    school_class: Mapped[str] = mapped_column(String, nullable=False, default="")
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="never_run")
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")


class Lesson(Base):
    """One class period pulled from Schulmanager's timetable (ADR-0026).

    Unlike `Homework`, a lesson has no local state to protect: the school's
    timetable is the whole truth, end to end. Each sync therefore replaces the
    synced window wholesale (delete, then reinsert) rather than reconciling
    row by row — there is nothing that could have diverged locally. `id` is a
    content hash so an unchanged lesson keeps the same id across syncs, which
    keeps the kiosk's rendering stable rather than churning on every poll.
    """

    __tablename__ = "lessons"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.id"), nullable=False, index=True
    )
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    room: Mapped[str] = mapped_column(String, nullable=False, default="")
    teacher: Mapped[str] = mapped_column(String, nullable=False, default="")
    canceled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Grade(Base):
    """One grade pulled from Schulmanager's grade book for the current school year.

    Like `Lesson`, this has no local state to protect — Schulmanager is the whole
    truth for a grade, end to end, so each sync replaces the child's rows
    wholesale rather than reconciling row by row. `id` is a content hash so an
    unchanged grade keeps the same id across syncs; that stability is what
    lets the backend track "has this one already been acknowledged" by id,
    even after it ages out of the module's own table (same relationship as
    `HomeworkCompletion` outliving a pruned `Homework` row).
    """

    __tablename__ = "grades"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.id"), nullable=False, index=True
    )
    grade_value: Mapped[float] = mapped_column(Float, nullable=False)
    out_of: Mapped[float] = mapped_column(Float, nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")


class SchoolLogin(Base):
    """One child's login at the school, entered in Admin (ADR-0071). The username and the password
    are encrypted; the rest is not secret. `connected` stays False after "disconnect"."""

    __tablename__ = "school_logins"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    password: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    student: Mapped[str] = mapped_column(String, nullable=False, default="")
    institution_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grade_scale: Mapped[str] = mapped_column(String, nullable=False, default="noten")
