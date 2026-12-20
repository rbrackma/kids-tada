"""Records the family stats need that nothing else keeps (ADR-0064, step 1).

- Each day's task count per list (`TaskDayCount`): only done tasks are stored elsewhere, so
  "8 of 10 done" would be lost by tomorrow. Written on every look at a child's tasks, and once
  more just before midnight, so the last write is the day's final state.
- Minutes played per day (`PlayTimeDay`), copied from the Steam module's own daily figures.

(The third record, a reward's title and price at purchase, is written by services/rewards.py
itself, in the same commit as the purchase.)

Nothing here may ever break what it rides along with: every entry point used outside a job
is best effort, logs and moves on.
"""
from __future__ import annotations

import logging
from collections import OrderedDict
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import PlayTimeDay, TaskDayCount

logger = logging.getLogger("uvicorn.error")

STEAM_TIMEOUT_SECONDS = 10.0
# How far back each copy from the Steam module looks. A missed night is caught up the next
# time; older days the module may have pruned simply stay as they were copied.
PLAY_TIME_LOOKBACK_DAYS = 14


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def record_task_day_counts(db: Session, child_id: str, day: date, tasks: list[dict]) -> None:
    """One row per list shown today: how many tasks it has and how many are done. A list that
    has disappeared since the last write keeps its earlier row, which is what the child saw."""
    counts: OrderedDict[str, dict] = OrderedDict()
    for task in tasks:
        list_id = task.get("section_id") or ""
        entry = counts.setdefault(list_id, {"label": task.get("section_label") or "", "total": 0, "done": 0})
        entry["total"] += 1
        entry["done"] += 1 if task.get("completed") else 0
    now = _now()
    for list_id, entry in counts.items():
        row = db.get(TaskDayCount, (child_id, list_id, day))
        if row is None:
            db.add(TaskDayCount(
                child_id=child_id, list_id=list_id, day=day, label=entry["label"],
                tasks_total=entry["total"], tasks_done=entry["done"], updated_at=now,
            ))
        elif (row.tasks_total, row.tasks_done, row.label) != (entry["total"], entry["done"], entry["label"]):
            row.tasks_total, row.tasks_done, row.label, row.updated_at = (
                entry["total"], entry["done"], entry["label"], now,
            )
    db.commit()


def record_task_day_counts_best_effort(db: Session, child_id: str, day: date, tasks: list[dict]) -> None:
    try:
        record_task_day_counts(db, child_id, day, tasks)
    except Exception:
        db.rollback()
        logger.exception("Could not record today's task counts for %s (ADR-0064)", child_id)


def record_all_task_day_counts(db: Session) -> None:
    """The nightly write: looks at every child's tasks once, which records them as a side
    effect of get_todays_tasks. A child the kiosk never showed that day is counted too."""
    from app.services.tasks import get_todays_tasks

    for child in settings.children:
        try:
            get_todays_tasks(db, child.id)
        except Exception:
            db.rollback()
            logger.exception("Nightly task count failed for %s (ADR-0064)", child.id)


def sync_steam_play_time(db: Session, today: date) -> int:
    """Copies each child's minutes played per day from the Steam module. Returns how many days
    were written. A child the module doesn't know (422) or a module that doesn't answer is
    skipped: the next run tries again."""
    url = settings.steam_provider_url
    if not url:
        return 0
    since = today - timedelta(days=PLAY_TIME_LOOKBACK_DAYS)
    written = 0
    for child in settings.children:
        try:
            response = httpx.get(
                f"{url.rstrip('/')}/people/{child.id}/playtime/days",
                params={"since": since.isoformat()}, timeout=STEAM_TIMEOUT_SECONDS,
            )
        except httpx.HTTPError:
            logger.info("Steam module unreachable, play time not copied for %s", child.id)
            continue
        if response.status_code in (404, 422):  # not linked to Steam, or an older module
            continue
        if response.is_error:
            logger.info("Steam module answered %s for %s's play time", response.status_code, child.id)
            continue
        now = _now()
        for item in response.json():
            day = date.fromisoformat(item["day"])
            minutes = int(item["minutes"])
            row = db.get(PlayTimeDay, (child.id, "steam", day))
            if row is None:
                db.add(PlayTimeDay(child_id=child.id, provider="steam", day=day, minutes=minutes, updated_at=now))
                written += 1
            elif row.minutes != minutes:
                row.minutes, row.updated_at = minutes, now
                written += 1
        db.commit()
    return written
