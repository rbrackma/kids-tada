"""Read-only timetable endpoint (ADR-0026).

Unlike homework, a lesson has nothing for a consumer to write back — the
school's timetable is the whole truth, end to end — so there is no
completion field and no matching POST endpoint here.
"""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Lesson, Subject

router = APIRouter(tags=["provider"])


class LessonOut(BaseModel):
    id: str
    child_id: str
    subject: str
    color: str
    day: date
    start: str
    end: str
    room: str
    teacher: str
    canceled: bool


def _to_out(row: Lesson, subject: Subject) -> LessonOut:
    return LessonOut(
        id=row.id,
        child_id=row.child_id,
        subject=subject.display_name or subject.name,
        color=subject.color,
        day=row.day,
        start=row.start.isoformat(),
        end=row.end.isoformat(),
        room=row.room,
        teacher=row.teacher,
        canceled=row.canceled,
    )


@router.get("/timetable", response_model=list[LessonOut])
def list_timetable(
    child_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[LessonOut]:
    query = db.query(Lesson, Subject).join(Subject, Subject.id == Lesson.subject_id)
    if child_id:
        query = query.filter(Lesson.child_id == child_id)
    if date_from:
        query = query.filter(Lesson.day >= date_from)
    if date_to:
        query = query.filter(Lesson.day <= date_to)

    rows = query.order_by(Lesson.day, Lesson.start).all()
    return [_to_out(lesson, subject) for lesson, subject in rows]
