"""Disk space for Admin → Système → Données (ADR-0086)."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.memory import KeepDays
from app.core.config import settings
from app.db.session import get_db
from app.services.disk_space import MEASURE_SECONDS, history
from app.services.memory import DISK, MAX_KEEP_DAYS, get_keep_days, set_keep_days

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
    keep_days: int
    lines: list[DiskLineOut]


@router.get("/disk/history", response_model=DiskHistoryOut)
def disk_history(
    days: int = Query(default=90, ge=0, le=MAX_KEEP_DAYS),  # 0: everything kept
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> DiskHistoryOut:
    return DiskHistoryOut(
        **asdict(history(db, days)), measure_seconds=MEASURE_SECONDS if settings.memory_sample_seconds > 0 else 0,
        keep_days=get_keep_days(db, DISK),
    )


@router.put("/admin/disk/keep-days", response_model=KeepDays)
def write_keep_days(body: KeepDays, db: Session = Depends(get_db)) -> KeepDays:  # noqa: B008 - FastAPI DI idiom
    """Older measurements go at the next one."""
    set_keep_days(db, body.keep_days, DISK)
    return body
