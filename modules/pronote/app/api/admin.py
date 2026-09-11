"""Admin dashboard endpoints for the Pronote module.

These are deliberately *not* part of the provider contract — they are this
module's own parent-facing controls (subject colours, school years, connection
health), and another country's module is free to expose a different set.
"""

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models import Homework, SchoolYear, Subject, SyncState

router = APIRouter(prefix="/admin", tags=["admin"])


class SubjectOut(BaseModel):
    id: int
    school_year_id: int
    name: str
    display_name: str
    color: str
    homework_count: int


class SubjectPatch(BaseModel):
    # Hex colour as used by the kiosk, e.g. "#4285f4".
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    display_name: str | None = None


class SchoolYearOut(BaseModel):
    id: int
    label: str
    starts_on: date
    ends_on: date
    is_active: bool
    homework_count: int


class SchoolYearPatch(BaseModel):
    label: str | None = None
    is_active: bool | None = None


class ChildStatusOut(BaseModel):
    child_id: str
    name: str
    school_class: str
    status: str
    detail: str
    last_run_at: datetime | None
    last_success_at: datetime | None
    homework_total: int
    pending_sync: int


@router.get("/status", response_model=list[ChildStatusOut])
def connection_status(
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[ChildStatusOut]:
    out = []
    for child in settings.children:
        state = db.get(SyncState, child.id)
        total = db.query(Homework).filter_by(child_id=child.id).count()
        pending = db.query(Homework).filter_by(child_id=child.id, push_pending=True).count()
        out.append(
            ChildStatusOut(
                child_id=child.id,
                name=child.name,
                school_class=state.school_class if state else "",
                status=state.status if state else "never_run",
                detail=state.detail if state else "",
                last_run_at=state.last_run_at if state else None,
                last_success_at=state.last_success_at if state else None,
                homework_total=total,
                pending_sync=pending,
            )
        )
    return out


@router.get("/subjects", response_model=list[SubjectOut])
def list_subjects(
    school_year_id: int | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[SubjectOut]:
    counts = dict(
        db.query(Homework.subject_id, func.count(Homework.id)).group_by(Homework.subject_id).all()
    )
    query = db.query(Subject)
    if school_year_id:
        query = query.filter_by(school_year_id=school_year_id)
    return [
        SubjectOut(
            id=s.id,
            school_year_id=s.school_year_id,
            name=s.name,
            display_name=s.display_name,
            color=s.color,
            homework_count=counts.get(s.id, 0),
        )
        for s in query.order_by(Subject.name).all()
    ]


@router.patch("/subjects/{subject_id}", response_model=SubjectOut)
def update_subject(
    subject_id: int,
    payload: SubjectPatch,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> SubjectOut:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Unknown subject")
    if payload.color is not None:
        subject.color = payload.color
    if payload.display_name is not None:
        subject.display_name = payload.display_name
    db.commit()
    count = db.query(Homework).filter_by(subject_id=subject.id).count()
    return SubjectOut(
        id=subject.id,
        school_year_id=subject.school_year_id,
        name=subject.name,
        display_name=subject.display_name,
        color=subject.color,
        homework_count=count,
    )


@router.get("/school-years", response_model=list[SchoolYearOut])
def list_school_years(
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[SchoolYearOut]:
    counts = dict(
        db.query(Homework.school_year_id, func.count(Homework.id))
        .group_by(Homework.school_year_id)
        .all()
    )
    return [
        SchoolYearOut(
            id=y.id,
            label=y.label,
            starts_on=y.starts_on,
            ends_on=y.ends_on,
            is_active=y.is_active,
            homework_count=counts.get(y.id, 0),
        )
        for y in db.query(SchoolYear).order_by(SchoolYear.starts_on.desc()).all()
    ]


@router.patch("/school-years/{year_id}", response_model=SchoolYearOut)
def update_school_year(
    year_id: int,
    payload: SchoolYearPatch,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> SchoolYearOut:
    year = db.get(SchoolYear, year_id)
    if year is None:
        raise HTTPException(status_code=404, detail="Unknown school year")
    if payload.label is not None:
        year.label = payload.label
    if payload.is_active:
        # Activating one year retires the others — exactly one is ever current.
        db.query(SchoolYear).filter(SchoolYear.id != year.id).update({"is_active": False})
        year.is_active = True
    elif payload.is_active is False:
        year.is_active = False
    db.commit()
    count = db.query(Homework).filter_by(school_year_id=year.id).count()
    return SchoolYearOut(
        id=year.id,
        label=year.label,
        starts_on=year.starts_on,
        ends_on=year.ends_on,
        is_active=year.is_active,
        homework_count=count,
    )
