"""Task occurrence management — resolves which tasks are active for a given day.

Google Tasks is the source of task titles and ownership (ADR-0012).
Completion *state* — what counts as done today, coin awards, undo — lives
entirely in our own DB (ADR-0003) and is never read back from Google. As of
ADR-0018 this module also best-effort *mirrors* that local state onto the
underlying Google Task (complete on completion, needsAction on undo) so a
parent's own Google Tasks view matches what the kiosk shows — one-way only;
a Google Tasks write failure never blocks the local completion/undo.
"""
import logging
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.models import CoinTransaction, TaskOccurrence
from app.services.coins import get_balance, get_todays_earned
from app.services.gtasks_sync import (
    build_service_for_token,
    complete_google_task,
    fetch_task_lists_for_token,
    fetch_tasks_for_token,
    uncomplete_google_task,
)
from app.utils import diagnose_list_title, extract_time_hint, make_occurrence_id

logger = logging.getLogger("uvicorn.error")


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


def _today_local() -> date:
    """Today's date in the household's configured timezone (settings.timezone),
    not `date.today()`'s container/system timezone — the Docker image never sets
    `TZ`, so that defaults to UTC regardless of where the household actually is,
    which can leave a completed task looking undone (or vice versa) for as long
    as the UTC/local offset around midnight, same failure mode coins.py's
    start_of_today_utc_naive() already guards against for coin totals.
    """
    return datetime.now(ZoneInfo(settings.timezone)).date()


def _all_google_tasks(child: ChildConfig) -> list[dict]:
    """This child's Google Tasks across all their mapped lists — every status,
    `needsAction` and `completed` alike.

    Google's own `status` is deliberately never used to decide what's shown or
    completable: our local `task_occurrences` rows (scoped by date) are the
    sole authority for "is this done today" (ADR-0003), exactly as before
    ADR-0018's write-back. Fetching (and displaying/re-completing) every task
    regardless of its current Google-side status is what keeps both the kiosk
    and the parent's Admin app showing the full task list — including one
    Google still shows `completed` from an earlier day it hasn't reset — since
    kids-tada's own per-day bookkeeping, not Google's checkbox, decides
    whether a task is pending again today.
    """
    tasks_by_child = fetch_tasks_for_token(child.token_file, [child])
    return tasks_by_child.get(child.id, [])


def get_todays_tasks(db: Session, child_id: str) -> tuple[list[dict], int, int, int, list[dict]]:
    """Today's tasks for one child, merged with local completion state, plus their balance,
    how many coins were gained and lost today (as separate totals, not netted), and any
    Google Tasks list-title compliance issues (ADR-0019) — see `_list_issues`."""
    child = _child_config(child_id)
    today = _today_local()
    google_tasks = _all_google_tasks(child)

    # undone_at.is_(None) is what makes a reset (parent undo) disappear from here —
    # the occurrence row survives (ADR-0014), but the child sees it as pending
    # again with no completion time, same as never having done it today.
    completed_at_by_id = {
        row.id: row.completed_at
        for row in db.query(TaskOccurrence.id, TaskOccurrence.completed_at).filter(
            TaskOccurrence.child_id == child_id,
            TaskOccurrence.occurrence_date == today,
            TaskOccurrence.undone_at.is_(None),
        )
    }

    tasks = [
        {
            "id": occurrence_id,
            "summary": task["title"],
            "completed": occurrence_id in completed_at_by_id,
            "completed_at": _completed_at_iso(completed_at_by_id.get(occurrence_id)),
            "start_iso": _start_iso(task, today),
            "section_label": task.get("_list_label"),
            "section_id": task.get("_list_id"),
        }
        for task in google_tasks
        for occurrence_id in [make_occurrence_id(task["id"], today.isoformat())]
    ]
    return (
        tasks, get_balance(db, child_id),
        *get_todays_earned(db, child_id), _list_issues(child),
    )


def _list_issues(child: ChildConfig) -> list[dict]:
    """Non-compliant Google Tasks list titles (ADR-0019) among this child's
    matched lists — a list that no longer follows the "DAYCODE - Childname -
    Label" convention still works (backward-compatible fallback matching), but
    is flagged here so the kiosk and Admin can nudge the parent to update it.
    """
    matched_lists = fetch_task_lists_for_token(child.token_file, [child]).get(child.id, [])
    issues = []
    for task_list in matched_lists:
        issue = diagnose_list_title(task_list["title"], child.name)
        if issue is not None:
            issues.append({
                "list_title": task_list["title"],
                "reason": issue.reason,
                "suggestion": issue.suggestion,
            })
    return issues


def _completed_at_iso(completed_at: datetime | None) -> str | None:
    """`TaskOccurrence.completed_at` as a UTC-offset ISO string the kiosk can
    hand straight to `new Date()`. The column is stored naive (SQLite has no
    timezone type), but its values are always UTC wall-clock (same convention
    as `start_of_today_utc_naive()` in `app.services.coins`) — so the naive
    value read back here is re-attached to UTC explicitly rather than left
    offset-less, which a browser would otherwise misread as its own local time.
    """
    if completed_at is None:
        return None
    return completed_at.replace(tzinfo=UTC).isoformat()


def _start_iso(task: dict, today: date) -> str | None:
    """This task's own effective start time, as a synthetic start_iso — used for its
    displayed time badge and for ordering it against sibling tasks in the same
    section.

    Google Tasks itself carries no time-of-day (ADR-0009). A task's own title
    (e.g. "Se coucher à 19h25") is the only source for this — there is no
    list-level time to fall back to any more (ADR-0019 dropped it: Google Tasks
    has no per-task time field, so repeating one on every task in a list added
    nothing a parent couldn't already read from the task's own title).
    """
    hint = extract_time_hint(task["title"])
    if hint is not None:
        hour, minute = hint
        return f"{today.isoformat()}T{hour:02d}:{minute:02d}:00"
    return None


def complete_task(
    db: Session, child_id: str, task_occurrence_id: str, coin_value: int
) -> tuple[int, int, int, int]:
    """Mark a task occurrence complete and award its coin, as a single atomic write.

    Returns (coins_awarded, new_balance, coins_gained_today, coins_lost_today).
    Raises UnknownChildError, TaskNotFoundError (ADR-0008), or
    AlreadyCompletedError (ADR-0005).

    The occurrence row and the coin transaction are added and committed together
    in one transaction, not two separate ones (award_coin() commits on its own,
    which is right for that function's own idempotency contract, but calling it
    here left a window where the coin could be committed and then the occurrence
    insert never make it — e.g. the process getting interrupted in between — so
    the child keeps the coin but the kiosk shows the task reverting to
    not-done, since get_todays_tasks() only trusts task_occurrences for that).
    """
    child = _child_config(child_id)
    today = _today_local()

    matching_task = next(
        (
            task
            for task in _all_google_tasks(child)
            if make_occurrence_id(task["id"], today.isoformat()) == task_occurrence_id
        ),
        None,
    )
    if matching_task is None:
        raise TaskNotFoundError(task_occurrence_id)

    previous = db.get(TaskOccurrence, task_occurrence_id)
    if previous is not None and previous.child_id == child_id and previous.undone_at is not None:
        _revive_undone(db, child_id, task_occurrence_id)
    else:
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

    _mirror_to_google(child, matching_task, complete_google_task)

    return coin_value, get_balance(db, child_id), *get_todays_earned(db, child_id)


def _revive_undone(db: Session, child_id: str, task_occurrence_id: str) -> None:
    """Prepare, inside the caller's transaction, to complete an occurrence a parent undid.

    The occurrence row survives an undo (ADR-0014), and so does the coin row from the
    first tick, which still holds the unique (child, occurrence) key. So a second tick
    has to (a) turn the row back into a completed one and (b) release the key by
    detaching the one award attached to it (the unique key allows only one). It keeps its amount, reason and date, and the
    reversal that cancelled it is untouched, so the history still reads +1, -1, +1.

    The `undone_at IS NOT NULL` filter is the concurrency gate, as in homework's
    reversal: of two taps landing right after an undo only one UPDATE matches a row, the
    other raises AlreadyCompletedError. Without it the second tap would detach the
    *first tap's* new award and pay twice.
    """
    revived = (
        db.query(TaskOccurrence)
        .filter(TaskOccurrence.id == task_occurrence_id, TaskOccurrence.undone_at.is_not(None))
        .update({"undone_at": None, "completed_at": datetime.now(UTC)}, synchronize_session=False)
    )
    if not revived:
        db.rollback()
        raise AlreadyCompletedError(task_occurrence_id)
    (
        db.query(CoinTransaction)
        .filter(
            CoinTransaction.child_id == child_id,
            CoinTransaction.task_occurrence_id == task_occurrence_id,
        )
        .update({"task_occurrence_id": None}, synchronize_session=False)
    )


def _mirror_to_google(child: ChildConfig, task: dict, patch_fn) -> None:
    """Best-effort write-back of local completion state onto the underlying
    Google Task (ADR-0018) — never raises, never blocks the caller.
    """
    try:
        service = build_service_for_token(child.token_file)
        patch_fn(service, task["_list_id"], task["id"])
    except Exception:
        logger.exception(
            "Failed to mirror completion state to Google Task %s for %s", task.get("id"), child.id
        )


def undo_task(db: Session, child_id: str, task_occurrence_id: str) -> tuple[int, int, int, int]:
    """Parent reverses a mistaken completion. Returns (coins_removed, new_balance,
    coins_gained_today, coins_lost_today).

    The row is never deleted (ADR-0014, same pattern as CoinBonus.revoked_at) —
    only `undone_at` is set, so history stays intact and get_todays_tasks() shows
    the task as pending again. Completing it again earns a fresh coin — see
    _revive_undone().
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

    _mirror_undo_to_google(occurrence)

    return coins_removed, get_balance(db, child_id), *get_todays_earned(db, child_id)


def _mirror_undo_to_google(occurrence: TaskOccurrence) -> None:
    """Best-effort: un-complete the same Google Task (ADR-0018). Needs a live
    lookup to recover the task's `_list_id` (not persisted locally). If the
    task can no longer be found (deleted list, etc.) this is skipped quietly —
    the local undo above has already succeeded regardless.
    """
    try:
        child = _child_config(occurrence.child_id)
        matching_task = next(
            (
                task
                for task in _all_google_tasks(child)
                if task["id"] == occurrence.google_task_id
            ),
            None,
        )
        if matching_task is None:
            logger.warning(
                "Could not find Google Task %s for %s to mirror the undo",
                occurrence.google_task_id, occurrence.child_id,
            )
            return
        _mirror_to_google(child, matching_task, uncomplete_google_task)
    except Exception:
        logger.exception(
            "Failed to mirror undo to Google Task %s for %s",
            occurrence.google_task_id, occurrence.child_id,
        )
