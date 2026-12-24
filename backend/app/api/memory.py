"""Memory figures for Admin's module panel (ADR-0054). Measure only."""

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.memory import (
    MAX_KEEP_DAYS,
    MIN_KEEP_DAYS,
    SUMMARY_DAYS,
    get_keep_days,
    set_keep_days,
    summarise,
)

router = APIRouter(tags=["modules"])


class MemoryOut(BaseModel):
    # A container's name, or "nas-available" for the NAS's available memory.
    container: str
    latest_mib: int | None
    latest_at: datetime | None
    typical_mib: int | None
    highest_mib: int | None
    lowest_mib: int | None
    daily_max: list[tuple[str, int]]


class MemoryReportOut(BaseModel):
    sample_seconds: int
    summary_days: int
    keep_days: int
    containers: list[MemoryOut]


@router.get("/memory", response_model=MemoryReportOut)
def memory_report(db: Session = Depends(get_db)) -> MemoryReportOut:  # noqa: B008 - FastAPI DI idiom
    return MemoryReportOut(
        sample_seconds=settings.memory_sample_seconds, summary_days=SUMMARY_DAYS, keep_days=get_keep_days(db),
        containers=[MemoryOut(**asdict(s)) for s in summarise(db)],
    )


class KeepDays(BaseModel):
    keep_days: int = Field(ge=MIN_KEEP_DAYS, le=MAX_KEEP_DAYS)


@router.put("/admin/memory/keep-days", response_model=KeepDays)
def write_keep_days(body: KeepDays, db: Session = Depends(get_db)) -> KeepDays:  # noqa: B008 - FastAPI DI idiom
    set_keep_days(db, body.keep_days)
    return body
