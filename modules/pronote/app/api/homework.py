"""The homework-provider contract the kiosk calls.

Nothing in these shapes is Pronote-specific: a module for another country's
system implements the same three endpoints and the kiosk does not change. The
kiosk owns coins and never learns about ENT logins; this module owns school
data and never learns about coins.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.clock import now_utc
from app.db.session import get_db
from app.models import Homework, SchoolYear, Subject
from app.services import logins
from app.services.pause import pause
from app.services.sync import push_completion, sync_all

router = APIRouter(tags=["provider"])

PROVIDER = "pronote"


class HomeworkOut(BaseModel):
    id: str
    child_id: str
    subject: str
    color: str
    description: str
    # External web links (videos, pages) to flag on the kiosk. May be empty.
    links: list[str] = []
    due_date: date
    done: bool
    # True while a local completion has not reached the upstream system yet.
    pending_sync: bool
    school_year: str


class CompletionIn(BaseModel):
    done: bool


class CompletionOut(BaseModel):
    homework: HomeworkOut
    # Whether the upstream system was updated during this request. False means
    # it was queued and a later sync will retry — the tick still counts locally.
    pushed_upstream: bool


def _to_out(row: Homework, subject: Subject, year: SchoolYear) -> HomeworkOut:
    return HomeworkOut(
        id=row.id,
        child_id=row.child_id,
        subject=subject.display_name or subject.name,
        color=subject.color,
        description=row.description,
        links=list(row.links or []),
        due_date=row.due_date,
        done=row.done,
        pending_sync=row.push_pending,
        school_year=year.label,
    )


@router.get("/provider")
def describe_provider(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    return {
        "provider": PROVIDER,
        "capabilities": ["read_homework", "write_completion", "read_timetable", "read_grades"],
        "children": [{"id": c.id, "name": c.name} for c in logins.children(db)],
    }


@router.get("/homework", response_model=list[HomeworkOut])
def list_homework(
    child_id: str | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    include_done: bool = True,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[HomeworkOut]:
    query = (
        db.query(Homework, Subject, SchoolYear)
        .join(Subject, Subject.id == Homework.subject_id)
        .join(SchoolYear, SchoolYear.id == Homework.school_year_id)
    )
    if child_id:
        query = query.filter(Homework.child_id == child_id)
    if due_from:
        query = query.filter(Homework.due_date >= due_from)
    if due_to:
        query = query.filter(Homework.due_date <= due_to)
    if not include_done:
        query = query.filter(Homework.done.is_(False))

    rows = query.order_by(Homework.due_date, Subject.name).all()
    return [_to_out(hw, subject, year) for hw, subject, year in rows]


@router.post("/homework/{homework_id}/completion", response_model=CompletionOut)
def set_completion(
    homework_id: str,
    payload: CompletionIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> CompletionOut:
    row = db.get(Homework, homework_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Unknown homework id")

    row.done = payload.done
    row.completed_at = now_utc() if payload.done else None
    # Marked pending before the push is attempted, so a crash mid-push still
    # leaves the change queued rather than silently dropped.
    row.push_pending = True
    db.commit()

    pushed = push_completion(db, row)
    db.refresh(row)

    subject = db.get(Subject, row.subject_id)
    year = db.get(SchoolYear, row.school_year_id)
    return CompletionOut(homework=_to_out(row, subject, year), pushed_upstream=pushed)


@router.post("/sync")
def trigger_sync(
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """At most once a minute; asked again before that, it answers the same (ADR-0081)."""
    results = pause.once("sync", lambda: sync_all(db))
    return {
        "synced": [
            {
                "child_id": r.child_id,
                "pulled": r.pulled,
                "created": r.created,
                "updated": r.updated,
                "pushed": r.pushed,
            }
            for r in results
        ]
    }
