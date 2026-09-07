"""Task occurrence management — resolves which tasks are active for a given day.

Google Tasks stays the read-only source of task titles and ownership
(ADR-0012); this module never writes back to it. Completion state lives
entirely in our own DB (ADR-0003).
"""
from datetime import UTC, date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.models import CoinTransaction, TaskOccurrence
from app.services.coins import get_balance, get_todays_earned
from app.services.gtasks_sync import fetch_tasks_for_token
from app.utils import extract_time_hint, make_occurrence_id


class UnknownChildError(Exception):
    """No CHILD_N_* config matches this child_id."""


class TaskNotFoundError(Exception):
    """This occurrence's Google Task is not currently assigned to this child (ADR-0008)."""


class AlreadyCompletedError(Exception):
    """This occurrence was already completed — idempotent no-op (ADR-0005)."""


class TaskNotOwnedError(Exception):
    """This occurrence belongs to a different child (ADR-0008-style ownership check)."""


class TaskAlreadyUndoneError(Exception):
    """Undo called twice on the same occurrence."""


def _child_config(child_id: str) -> ChildConfig:
    for child in settings.children:
        if child.id == child_id:
            return child
    raise UnknownChildError(child_id)


def _active_google_tasks(child: ChildConfig) -> list[dict]:
    """This child's not-yet-done Google Tasks, across all their mapped lists."""
    tasks_by_child = fetch_tasks_for_token(child.token_file, [child])
    tasks = tasks_by_child.get(child.id, [])
    return [t for t in tasks if t.get("status", "needsAction") == "needsAction"]


def get_todays_tasks(db: Session, child_id: str) -> tuple[list[dict], int, int]:
    """Today's tasks for one child, merged with local completion state, plus their balance
    and how many coins were added today (net of any same-day reversals)."""
    child = _child_config(child_id)
    today = date.today()  # noqa: DTZ011 - household local day, not UTC (TIMEZONE setting)
    google_tasks = _active_google_tasks(child)

    completed_ids = {
        row.id
        for row in db.query(TaskOccurrence.id).filter(
            TaskOccurrence.child_id == child_id,
            TaskOccurrence.occurrence_date == today,
            TaskOccurrence.undone_at.is_(None),
        )
    }

    tasks = [
        {
            "id": occurrence_id,
            "summary": task["title"],
            "completed": occurrence_id in completed_ids,
            "start_iso": _start_iso(task, today),
            "section_label": task.get("_list_label"),
            "section_time": task.get("_list_time"),
        }
        for task in google_tasks
        for occurrence_id in [make_occurrence_id(task["id"], today.isoformat())]
    ]
    return tasks, get_balance(db, child_id), get_todays_earned(db, child_id)


def _start_iso(task: dict, today: date) -> str | None:
    """This task's own effective start time, as a synthetic start_iso — used for its
    displayed time badge and for ordering it against sibling tasks in the same
    section, not for which section it belongs to (see `section_time`).

    Google Tasks itself carries no time-of-day (ADR-0009). A task's own title
    (e.g. "Se coucher à 19h25") takes priority when present — a parent grouping
    several tasks under one list time (e.g. "Lina - 20:00 - Coucher") still wants
    an individually-timed task within it to show and sort by its own precise time,
    not the list's blanket one. Falls back to the containing list's title-derived
    `_list_time` (tagged on by gtasks_sync.fetch_tasks_for_children) when the task's
    own title carries no hint.
    """
    hint = extract_time_hint(task["title"])
    if hint is not None:
        hour, minute = hint
        return f"{today.isoformat()}T{hour:02d}:{minute:02d}:00"

    list_time = task.get("_list_time")
    if list_time:
        return f"{today.isoformat()}T{list_time}:00"
    return None


def complete_task(
    db: Session, child_id: str, task_occurrence_id: str, coin_value: int
) -> tuple[int, int, int]:
    """Mark a task occurrence complete and award its coin, as a single atomic write.

    Returns (coins_awarded, new_balance, coins_today). Raises UnknownChildError,
    TaskNotFoundError (ADR-0008), or AlreadyCompletedError (ADR-0005).

    The occurrence row and the coin transaction are added and committed together
    in one transaction, not two separate ones (award_coin() commits on its own,
    which is right for that function's own idempotency contract, but calling it
    here left a window where the coin could be committed and then the occurrence
    insert never make it — e.g. the process getting interrupted in between — so
    the child keeps the coin but the kiosk shows the task reverting to
    not-done, since get_todays_tasks() only trusts task_occurrences for that).
    """
    child = _child_config(child_id)
    today = date.today()  # noqa: DTZ011 - household local day, not UTC (TIMEZONE setting)

    matching_task = next(
        (
            task
            for task in _active_google_tasks(child)
            if make_occurrence_id(task["id"], today.isoformat()) == task_occurrence_id
        ),
        None,
    )
    if matching_task is None:
        raise TaskNotFoundError(task_occurrence_id)

    db.add(TaskOccurrence(
        id=task_occurrence_id,
        child_id=child_id,
        google_task_id=matching_task["id"],
        occurrence_date=today,
        title=matching_task["title"],
        completed_at=datetime.now(UTC),
    ))
    db.add(CoinTransaction(
        child_id=child_id, task_occurrence_id=task_occurrence_id, amount=coin_value, reason="task_completion",
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AlreadyCompletedError(task_occurrence_id) from None

    return coin_value, get_balance(db, child_id), get_todays_earned(db, child_id)


def undo_task(db: Session, child_id: str, task_occurrence_id: str) -> tuple[int, int, int]:
    """Parent reverses a mistaken completion. Returns (coins_removed, new_balance, coins_today).

    The row is never deleted (ADR-0014, same pattern as CoinBonus.revoked_at) —
    only `undone_at` is set, so history stays intact and get_todays_tasks() shows
    the task as pending again.

    Known limitation: because award_coin() idempotency is a real DB unique
    constraint on (child_id, task_occurrence_id), the same occurrence can't be
    completed for a fresh coin again the same day — see ADR-0014. Use a coin
    bonus instead if a genuine same-day redo should be rewarded.
    """
    occurrence = db.query(TaskOccurrence).filter(TaskOccurrence.id == task_occurrence_id).first()
    if occurrence is None:
        raise TaskNotFoundError(task_occurrence_id)
    if occurrence.child_id != child_id:
        raise TaskNotOwnedError(task_occurrence_id)
    if occurrence.undone_at is not None:
        raise TaskAlreadyUndoneError(task_occurrence_id)

    original_award = (
        db.query(CoinTransaction)
        .filter(
            CoinTransaction.child_id == child_id,
            CoinTransaction.task_occurrence_id == task_occurrence_id,
            CoinTransaction.amount > 0,
        )
        .first()
    )
    coins_removed = original_award.amount if original_award else 0

    occurrence.undone_at = datetime.now(UTC)
    if coins_removed:
        db.add(CoinTransaction(
            child_id=child_id, task_occurrence_id=None,
            amount=-coins_removed, reason="task_undo",
        ))
    db.commit()

    return coins_removed, get_balance(db, child_id), get_todays_earned(db, child_id)
