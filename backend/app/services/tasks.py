"""Task occurrence management — resolves which tasks are active for a given day.

A `TaskProvider` (task_provider.py, ADR-0044) is the source of task titles and ownership
(ADR-0012) — Google Tasks today, and the only thing this module knows about it is that name.
Completion *state* — what counts as done today, coin awards, undo — lives entirely in our own
DB (ADR-0003) and is never read back from the provider. This module also best-effort *mirrors*
that local state onto the provider (complete on completion, reopen on undo, ADR-0018) so a
parent's own view there matches what the kiosk shows — one-way only; a mirror failure never
blocks the local completion/undo.
"""
import logging
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.models import CoinTransaction, TaskOccurrence
from app.services import screen_time, stats_records
from app.services.coins import get_balance, get_todays_earned
from app.services.task_provider import ProviderSetupError, ProviderTask, get_task_provider
from app.utils import extract_time_hint, make_occurrence_id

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


def get_todays_tasks(
    db: Session, child_id: str
) -> tuple[list[dict], int, int, int, list[dict], dict | None]:
    """Today's tasks for one child, merged with local completion state, plus their balance,
    how many coins were gained and lost today (as separate totals, not netted), any
    diagnostics the provider has about this child's own setup (ADR-0019, for Google Tasks),
    and — only when there is no task at all — why not (ADR-0056), else None."""
    child = _child_config(child_id)
    today = _today_local()
    provider = get_task_provider(child)
    try:
        provider_tasks = provider.list_tasks(child, today)
    except ProviderSetupError as exc:
        return [], get_balance(db, child_id), *get_todays_earned(db, child_id), [], exc.status

    # undone_at.is_(None) is what makes a reset (parent undo) disappear from here —
    # the occurrence row survives (ADR-0014), but the child sees it as pending
    # again with no completion time, same as never having done it today.
    completed_at_by_id = _completed_today(db, child_id, today)
    # Every poll also re-checks screen-time rewards (ADR-0046), so a list that became
    # complete some other way (a parent deleting its last pending task) is noticed too.
    screen_time.sync_rewards_best_effort(db, child_id, today, provider_tasks, set(completed_at_by_id))

    tasks = [
        {
            "id": occurrence_id,
            "summary": task.title,
            "completed": occurrence_id in completed_at_by_id,
            "completed_at": _completed_at_iso(completed_at_by_id.get(occurrence_id)),
            "start_iso": _start_iso(task.title, today, task.time),
            "section_label": task.section_label,
            "section_id": task.section_id,
            # Only a provider whose order is the parent's own (built-in lists, ADR-0063).
            **({"order": task.order} if task.order is not None else {}),
        }
        for task in provider_tasks
        for occurrence_id in [make_occurrence_id(task.id, today.isoformat())]
    ]
    # The day's count per list, for the family stats (ADR-0064): never in the way of the answer.
    stats_records.record_task_day_counts_best_effort(db, child_id, today, tasks)
    issues = [
        {
            "list_title": issue.list_title, "reason": issue.reason, "suggestion": issue.suggestion,
            "code": issue.code, "params": issue.params,
        }
        for issue in provider.diagnostics(child)
    ]
    return tasks, get_balance(db, child_id), *get_todays_earned(db, child_id), issues, _setup_if_empty(
        provider, child, today, tasks
    )


def _setup_if_empty(provider, child: ChildConfig, today: date, tasks: list[dict]) -> dict | None:
    """Why the column is empty (ADR-0056) — asked only when it is, so a normal poll costs no
    extra call to the provider. A provider without `setup_status` (a test double) says
    nothing, and so does one that fails: an explanation is never worth a failed poll."""
    if tasks or not hasattr(provider, "setup_status"):
        return None
    try:
        return provider.setup_status(child, today)
    except Exception:
        logger.exception("Could not work out why %s has no task", child.id)
        return None


def _completed_today(db: Session, child_id: str, today: date) -> dict[str, datetime]:
    """Occurrence id -> completion time, for every task this child has done today and
    that has not been undone."""
    return {
        row.id: row.completed_at
        for row in db.query(TaskOccurrence.id, TaskOccurrence.completed_at).filter(
            TaskOccurrence.child_id == child_id,
            TaskOccurrence.occurrence_date == today,
            TaskOccurrence.undone_at.is_(None),
        )
    }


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


def _start_iso(title: str, today: date, time: str | None = None) -> str | None:
    """A task's own effective start time, as a synthetic start_iso — used for its displayed
    time badge and for ordering it against sibling tasks in the same section.

    This is provider-independent on purpose: no provider has a per-task time field (Google
    Tasks doesn't, ADR-0009), and there is no list-level time to fall back to either
    (ADR-0019 dropped it — repeating one on every task in a list added nothing a parent
    couldn't already read from the task's own title). Whatever a parent typed into a task's
    title is the only source, whichever provider that title came from — except a built-in
    task's own `time` (ADR-0063), which comes first when set.
    """
    if time:  # a built-in task's own time field (ADR-0063) comes first
        return f"{today.isoformat()}T{time}:00"
    hint = extract_time_hint(title)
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
    provider = get_task_provider(child)

    provider_tasks = provider.list_tasks(child, today)
    matching_task: ProviderTask | None = next(
        (
            task
            for task in provider_tasks
            if make_occurrence_id(task.id, today.isoformat()) == task_occurrence_id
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
            google_task_id=matching_task.id,
            occurrence_date=today,
            title=matching_task.title,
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

    _mirror_best_effort("completion", provider.complete, child, matching_task)
    # This tick may have finished the whole list: earn its screen-time reward now, so the
    # kiosk can show it straight away rather than at the next poll (ADR-0046).
    screen_time.sync_rewards_best_effort(
        db, child_id, today, provider_tasks, set(_completed_today(db, child_id, today))
    )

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


def _mirror_best_effort(action: str, fn, *args) -> None:
    """Calls `fn(*args)` and never lets it fail the caller (ADR-0018): the provider mirror is
    best-effort by contract, and this is the core's own backstop — a provider that violates
    that contract (raises anyway) must not be able to turn an already-committed local
    completion or undo into a failed request.
    """
    try:
        fn(*args)
    except Exception:
        logger.exception("Task provider failed to mirror a %s", action)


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

    _mirror_best_effort("undo", _mirror_undo, occurrence.child_id, occurrence.google_task_id)
    _withdraw_screen_time_after_undo(db, child_id, occurrence.occurrence_date)

    return coins_removed, get_balance(db, child_id), *get_todays_earned(db, child_id)


def _withdraw_screen_time_after_undo(db: Session, child_id: str, occurrence_date: date) -> None:
    """An undo can make a finished list unfinished again: withdraw its screen-time reward
    at once if the child has not claimed it yet, rather than leaving it claimable until
    the next poll (ADR-0046). Costs one provider call, and only when the undone task is
    from today and the child has a rule at all. Never fails the undo."""
    today = _today_local()
    if occurrence_date != today or not screen_time.has_active_rules(db, child_id):
        return
    try:
        child = _child_config(child_id)
        provider_tasks = get_task_provider(child).list_tasks(child, today)
    except Exception:
        logger.exception("Could not re-check screen-time rewards after an undo")
        return
    screen_time.sync_rewards_best_effort(
        db, child_id, today, provider_tasks, set(_completed_today(db, child_id, today))
    )


def _mirror_undo(child_id: str, task_id: str) -> None:
    """Looks up this child's config fresh (only the id was persisted locally, on
    `TaskOccurrence`) and asks the provider to reopen the task. Wrapped by
    `_mirror_best_effort` in the caller — this itself only needs to exist as a plain
    function `_mirror_best_effort` can call with no arguments of its own to unpack.
    """
    child = _child_config(child_id)
    get_task_provider(child).reopen(child, task_id)
