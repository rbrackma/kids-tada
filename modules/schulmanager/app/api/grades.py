"""Read-only grades endpoint (ADR-0028), the grade book for the current school year.

Like the timetable, a grade has nothing for a consumer to write back — Schulmanager
has no "tick" for a grade — so this is a single GET and nothing else. Deciding
which grades count as "good enough to show" and awarding coins both live on
the kiosk backend, never here (same split as homework/timetable, ADR-0022).
"""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Grade, Subject

router = APIRouter(tags=["provider"])


class GradeOut(BaseModel):
    id: str
    child_id: str
    subject: str
    color: str
    grade_value: float
    out_of: float
    date: date
    comment: str


def _to_out(row: Grade, subject: Subject) -> GradeOut:
    return GradeOut(
        id=row.id,
        child_id=row.child_id,
        subject=subject.display_name or subject.name,
        color=subject.color,
        grade_value=row.grade_value,
        out_of=row.out_of,
        date=row.date,
        comment=row.comment,
    )


@router.get("/grades", response_model=list[GradeOut])
def list_grades(
    child_id: str | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[GradeOut]:
    query = db.query(Grade, Subject).join(Subject, Subject.id == Grade.subject_id)
    if child_id:
        query = query.filter(Grade.child_id == child_id)

    rows = query.order_by(Grade.date.desc()).all()
    return [_to_out(grade, subject) for grade, subject in rows]
