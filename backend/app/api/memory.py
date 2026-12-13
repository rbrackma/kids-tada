"""Memory figures for Admin's module panel (ADR-0054). Read-only; measure only."""

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.memory import KEEP_DAYS, SUMMARY_DAYS, summarise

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
        sample_seconds=settings.memory_sample_seconds, summary_days=SUMMARY_DAYS, keep_days=KEEP_DAYS,
        containers=[MemoryOut(**asdict(s)) for s in summarise(db)],
    )
