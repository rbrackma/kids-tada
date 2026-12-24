"""Disk space for Admin → Système → Données (ADR-0086)."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.disk_space import KEEP_DAYS, MEASURE_SECONDS, history

router = APIRouter(tags=["modules"])


class DiskLineOut(BaseModel):
    # A container's name, or "nas".
    container: str
    # "program", "files", "gifs", "exports", or a database file's name; for the NAS, "free" and "total".
    item: str
    # (start of the day in seconds since 1970, bytes)
    points: list[tuple[int, int]]


class DiskHistoryOut(BaseModel):
    start: int
    end: int
    step_seconds: int
    # 0: switched off, together with the memory (MEMORY_SAMPLE_SECONDS=0).
    measure_seconds: int
    lines: list[DiskLineOut]


@router.get("/disk/history", response_model=DiskHistoryOut)
def disk_history(
    days: int = Query(default=90, ge=0, le=KEEP_DAYS),  # 0: everything kept
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> DiskHistoryOut:
    return DiskHistoryOut(
        **asdict(history(db, days)), measure_seconds=MEASURE_SECONDS if settings.memory_sample_seconds > 0 else 0,
    )
