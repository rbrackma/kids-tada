"""Memory figures for Admin: two numbers on each module's card (ADR-0054), charts on their own page (ADR-0085)."""

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.memory import (
    MAX_KEEP_DAYS,
    MIN_KEEP_DAYS,
    SUMMARY_DAYS,
    get_keep_days,
    history,
    nas_total_mib,
    set_keep_days,
    summarise,
)

router = APIRouter(tags=["modules"])


class MemoryOut(BaseModel):
    # A container's name, or "nas-available" for the NAS's available memory.
    container: str
    latest_mib: int | None
    latest_at: datetime
    typical_mib: int
    highest_mib: int
    lowest_mib: int
    # Always empty: an Admin page opened before the charts came still reads it, until it is reloaded.
    daily_max: list[tuple[str, int]] = []


class MemoryReportOut(BaseModel):
    sample_seconds: int
    summary_days: int
    keep_days: int
    # All the memory the NAS has; None where it can't be read (off Linux).
    total_mib: int | None
    containers: list[MemoryOut]


@router.get("/memory", response_model=MemoryReportOut)
def memory_report(db: Session = Depends(get_db)) -> MemoryReportOut:  # noqa: B008 - FastAPI DI idiom
    return MemoryReportOut(
        sample_seconds=settings.memory_sample_seconds, summary_days=SUMMARY_DAYS, keep_days=get_keep_days(db),
        total_mib=nas_total_mib(),
        containers=[MemoryOut(**asdict(s)) for s in summarise(db)],
    )


class MemoryLineOut(BaseModel):
    container: str
    # (start of the step in seconds since 1970, lowest, average, highest)
    points: list[tuple[int, int, int, int]]


class MemoryHistoryOut(BaseModel):
    start: int
    end: int
    step_seconds: int
    sample_seconds: int
    keep_days: int
    # All the memory the NAS has; None where it can't be read (off Linux).
    total_mib: int | None
    containers: list[MemoryLineOut]


@router.get("/memory/history", response_model=MemoryHistoryOut)
def memory_history(
    days: int = Query(default=30, ge=0, le=MAX_KEEP_DAYS),  # 0: everything kept
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> MemoryHistoryOut:
    past = history(db, days)
    return MemoryHistoryOut(
        start=past.start, end=past.end, step_seconds=past.step_seconds,
        sample_seconds=settings.memory_sample_seconds, keep_days=get_keep_days(db), total_mib=nas_total_mib(),
        containers=[MemoryLineOut(container=name, points=points) for name, points in past.points.items()],
    )


class KeepDays(BaseModel):
    keep_days: int = Field(ge=MIN_KEEP_DAYS, le=MAX_KEEP_DAYS)


@router.put("/admin/memory/keep-days", response_model=KeepDays)
def write_keep_days(body: KeepDays, db: Session = Depends(get_db)) -> KeepDays:  # noqa: B008 - FastAPI DI idiom
    set_keep_days(db, body.keep_days)
    return body
