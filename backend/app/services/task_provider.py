"""The seam between the task/coin core and whichever system supplies tasks (ADR-0044, step 1).

`services/tasks.py` no longer knows anything Google-shaped: it asks a `TaskProvider` for a
child's tasks, tells it when one is completed or reopened, and asks it for diagnostics.

Three implementations (ADR-0063 for the first two):
* `GoogleTasksProvider` — Google Tasks is the source. It wraps `gtasks_sync.py` (every Google
  idea — the DAYCODE convention, ADR-0019; one OAuth token shared by several children — stays
  in that pair of files), keeps a local copy of what it reads (`task_lists.py`), and falls
  back on that copy while Google doesn't answer.
* `BuiltInTaskProvider` — lists edited in Admin, read from the same tables.
* `DemoTaskProvider` — DEMO_MODE's sample child (ADR-0056).

Each child's own source setting picks between the first two on every call; DEMO_MODE installs
the third. `ChildConfig` still carries the Google fields (`task_list_prefix`,
`token_file`), now optional, which the built-in provider ignores.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Protocol

from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

from app.core.config import ChildConfig
from app.services import task_lists
from app.services.gtasks_sync import (
    build_service_for_token,
    complete_google_task,
    diagnose_child_setup,
    fetch_child_lists_with_tasks,
    fetch_task_lists_for_token,
    fetch_tasks_for_token,
    uncomplete_google_task,
)
from app.services.pause import pause
from app.utils import diagnose_list_title, parse_list_title

logger = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class ProviderTask:
    """One task, in terms the core understands — nothing Google-shaped survives past this.

    `id` must stay the same for the same real-world task across every call: the core builds
    its own occurrence id from it (`{id}_{date}`, see `make_occurrence_id`), so a provider
    whose id changed under it would silently start a new occurrence rather than update the
    existing one.
    """

    id: str
    title: str
    # Which group this task belongs to, and that group's own id (a Google Tasks list today).
    # `section_id` is what the kiosk and Admin key their on-screen grouping by, falling back
    # to `section_label` only when it is absent, so it must be just as stable as `id`.
    section_label: str
    section_id: str
    # A built-in task's own "HH:MM" (ADR-0063); a Google task carries its time in its title.
    time: str | None = None
    # Its place in its list, for a provider whose order is the parent's own (built-in lists);
    # None leaves the kiosk's order as it was (by time, then title).
    order: int | None = None


@dataclass(frozen=True)
class ListIssue:
    """Something about a child's own setup worth telling a parent about — the Google Tasks
    list-title convention (ADR-0019) today. A provider with nothing to say returns none."""

    list_title: str
    reason: str
    suggestion: str
    # `reason` as a code and its values, for Admin to translate (ADR-0051).
    code: str = ""
    params: dict[str, str | int] = field(default_factory=dict)


@dataclass(frozen=True)
class TaskGroup:
    """One group of tasks — a Google Tasks list today — as a parent picks it for a
    screen-time rule (ADR-0046). `id` is the same value as `ProviderTask.section_id`.
    `label` is what the kiosk shows as the section title; `title` is the list's full
    title, day code included, so a parent can tell two lists with the same label apart.
    """

    id: str
    label: str
    title: str


class ProviderSetupError(Exception):
    """A child's tasks can't be read because of how things are set up — a token file that
    isn't there, a token Google no longer accepts — not because of a passing outage. The
    core then shows the child an empty column that explains itself (ADR-0056) instead of
    failing the request: no retry would ever fix it, only a parent."""

    def __init__(self, status: dict):
        super().__init__(status.get("state"))
        self.status = status


class TaskProvider(Protocol):
    """What `services/tasks.py` needs from a source of tasks."""

    def list_tasks(self, child: ChildConfig, today: date) -> list[ProviderTask]:
        """Every task for this child that is relevant on `today` — pending and completed
        alike: whether something counts as done *today* is entirely this project's own
        bookkeeping (ADR-0003), never asked of the provider. `today` is the core's own
        notion of the date (`_today_local()`), passed in rather than recomputed here, so
        the two can never disagree about which day's occurrences they mean.
        """
        ...

    def complete(self, child: ChildConfig, task: ProviderTask) -> None:
        """Best-effort mirror of a completion (ADR-0018). Must never raise: the core also
        guards this call, but a provider must not rely on that as its only safety net.
        """
        ...

    def reopen(self, child: ChildConfig, task_id: str) -> None:
        """Best-effort mirror of an undo. Same contract as `complete`."""
        ...

    def diagnostics(self, child: ChildConfig) -> list[ListIssue]:
        """Anything about this child's own setup worth surfacing to a parent."""
        ...

    def list_groups(self, child: ChildConfig) -> list[TaskGroup]:
        """Every group of this child's tasks, whatever day it is active on — a rule can
        target a list that only shows up on Wednesdays."""
        ...

    def setup_status(self, child: ChildConfig, today: date) -> dict:
        """Why this child might have no task today (ADR-0056): a dict with `state` ("ok"
        when nothing is wrong) and what the kiosk needs to explain it. Must never raise."""
        ...


def _once(kind: str, child: ChildConfig, today: date | None, call):
    """Google is asked once a minute at most for each of these (ADR-0081). The rest of the key is
    what decides the answer: changed in Admin, it is asked for again at once."""
    return pause.once((kind, child.id, child.name, child.task_list_prefix, child.token_file, today), call)


class GoogleTasksProvider:
    """The only implementation so far. A thin reshaping: every Google Tasks call still goes
    through `gtasks_sync.py`, unchanged.
    """

    def list_tasks(self, child: ChildConfig, today: date) -> list[ProviderTask]:
        try:
            if not child.token_file:
                # No Google connection chosen: a setup problem, not an outage.
                raise FileNotFoundError("no Google connection")
            tasks_by_child = _once("tasks", child, today, lambda: self._fetch(child, today))
        except (FileNotFoundError, RefreshError) as exc:
            # Both are about setup, never transient. Tasks then come from the local copy
            # (ADR-0063) while a parent fixes it; with no copy yet, the column explains
            # itself (ADR-0056).
            status = self.setup_status(child, today)
            state = status.get("state")
            _connections.failed(child.token_file, state if state in _FAILURE_STATES else "token_invalid")
            copied = _from_copy(child, today)
            if copied is not None:
                return copied
            raise ProviderSetupError(status) from exc
        except Exception as exc:
            # Network, Google's 5xx, the API switched off. Same fallback; with no copy it
            # still raises, so the kiosk keeps showing what it had cached (ADR-0021).
            api_off = isinstance(exc, HttpError) and getattr(exc.resp, "status", None) == 403
            _connections.failed(child.token_file, "api_disabled" if api_off else "unreachable")
            copied = _from_copy(child, today)
            if copied is not None:
                logger.warning("Google Tasks unreachable for %s: showing the local copy", child.id)
                return copied
            raise
        _connections.ok(child.token_file)
        return self._to_provider_tasks(tasks_by_child, child.id)

    def _fetch(self, child: ChildConfig, today: date) -> dict[str, list[dict]]:
        tasks_by_child = fetch_tasks_for_token(child.token_file, [child], today)
        self._update_copy(child, tasks_by_child.get(child.id, []))
        return tasks_by_child

    @staticmethod
    def _matched_lists(child: ChildConfig) -> list[dict]:
        found = _once("lists", child, None, lambda: fetch_task_lists_for_token(child.token_file, [child]))
        return found.get(child.id, [])

    @staticmethod
    def _update_copy(child: ChildConfig, google_tasks: list[dict]) -> None:
        """Kids-TaDa's copy of Google (ADR-0063): today's lists on every poll, every list at
        most every `_FULL_COPY_EVERY_SECONDS`. Best-effort: a failed copy never fails a poll."""
        try:
            with task_lists.open_session() as db:
                task_lists.mirror_today(db, child.id, google_tasks)
                if _full_copy_due(child.id):
                    task_lists.mirror_all(db, child.id, fetch_child_lists_with_tasks(child.token_file, child))
                    _copied_at[child.id] = datetime.now(UTC)
        except Exception:
            logger.exception("Could not update the local copy of Google Tasks for %s", child.id)

    def setup_status(self, child: ChildConfig, today: date) -> dict:
        return _once("setup", child, today, lambda: diagnose_child_setup(child, today))

    def complete(self, child: ChildConfig, task: ProviderTask) -> None:
        self._mirror(child, task, complete_google_task)

    def reopen(self, child: ChildConfig, task_id: str) -> None:
        # No `today` to filter by: an undo has to find the task whatever day it happens to
        # run on, not only a day a weekday-coded list (ADR-0019) also lists it on. This
        # matches the mirror's behaviour before ADR-0044 exactly, quirk included — undoing
        # on a day the list excludes silently finds nothing to mirror.
        all_now = self._to_provider_tasks(fetch_tasks_for_token(child.token_file, [child]), child.id)
        matching = next((t for t in all_now if t.id == task_id), None)
        if matching is None:
            logger.warning("Could not find Google Task %s for %s to mirror the undo", task_id, child.id)
            return
        self._mirror(child, matching, uncomplete_google_task)

    def diagnostics(self, child: ChildConfig) -> list[ListIssue]:
        if _connections.failing(child.token_file):
            return []  # tasks came from the copy; the kiosk's pop-up says why (ADR-0063)
        matched_lists = self._matched_lists(child)
        issues = []
        for task_list in matched_lists:
            issue = diagnose_list_title(task_list["title"], child.name)
            if issue is not None:
                issues.append(
                    ListIssue(
                        list_title=task_list["title"], reason=issue.reason, suggestion=issue.suggestion,
                        code=issue.code, params=issue.params or {},
                    )
                )
        return issues

    def list_groups(self, child: ChildConfig) -> list[TaskGroup]:
        try:
            matched_lists = self._matched_lists(child)
        except Exception:
            groups = _groups_from_copy(child)
            if groups:
                return groups
            raise
        groups = []
        for task_list in matched_lists:
            parsed = parse_list_title(task_list["title"])
            label = parsed[2] if parsed is not None else task_list["title"]
            groups.append(TaskGroup(id=task_list["id"], label=label, title=task_list["title"]))
        return groups

    @staticmethod
    def _to_provider_tasks(tasks_by_child: dict, child_id: str) -> list[ProviderTask]:
        return [
            ProviderTask(id=t["id"], title=t["title"], section_label=t["_list_label"], section_id=t["_list_id"])
            for t in tasks_by_child.get(child_id, [])
        ]

    @staticmethod
    def _mirror(child: ChildConfig, task: ProviderTask, patch_fn) -> None:
        """Best-effort write-back (ADR-0018) — never raises, never blocks the caller."""
        try:
            service = build_service_for_token(child.token_file)
            patch_fn(service, task.section_id, task.id)
        except Exception:
            logger.exception("Failed to mirror completion state to Google Task %s for %s", task.id, child.id)


class BuiltInTaskProvider:
    """Lists kept in Kids-TaDa's own database and edited in Admin → Listes (ADR-0063; ADR-0044
    step 2). Recurrence is ours: a task shows every day its list is active. Nothing to write
    back anywhere."""

    def list_tasks(self, child: ChildConfig, today: date) -> list[ProviderTask]:
        with task_lists.open_session() as db:
            return _provider_tasks(task_lists.tasks_on(db, child.id, today.weekday()))

    def complete(self, child: ChildConfig, task: ProviderTask) -> None:
        return None

    def reopen(self, child: ChildConfig, task_id: str) -> None:
        return None

    def diagnostics(self, child: ChildConfig) -> list[ListIssue]:
        return []

    def list_groups(self, child: ChildConfig) -> list[TaskGroup]:
        return _groups_from_copy(child)

    def setup_status(self, child: ChildConfig, today: date) -> dict:
        base = {"match_rule": child.name, "lists_seen": [], "matched_lists": [], "closest": None}
        try:
            with task_lists.open_session() as db:
                lists = task_lists.lists_for_child(db, child.id)
        except Exception:
            logger.exception("Could not read the built-in lists of %s", child.id)
            return {**base, "state": "ok"}
        if not lists:
            return {**base, "state": "no_builtin_list"}
        labels = [lst.label for lst in lists]
        today_lists = [lst for lst in lists if lst.days[today.weekday()] == "1"]
        return {**base, "state": "ok" if today_lists else "no_list_today", "matched_lists": labels[:12]}


def _provider_tasks(pairs) -> list[ProviderTask]:
    return [
        ProviderTask(id=item.id, title=item.title, section_label=task_list.label,
                     section_id=task_list.id, time=item.time, order=item.position)
        for task_list, item in pairs
    ]


def _from_copy(child: ChildConfig, today: date) -> list[ProviderTask] | None:
    """Today's tasks from the local copy of Google (ADR-0063), or None when there is no copy
    of this child's lists to fall back on. Copied tasks keep their time in their title, and
    the kiosk's usual order, as when they come from Google."""
    try:
        with task_lists.open_session() as db:
            if not task_lists.has_lists(db, child.id):
                return None
            pairs = task_lists.tasks_on(db, child.id, today.weekday())
    except Exception:
        logger.exception("Could not read the local copy of Google Tasks for %s", child.id)
        return None
    return [
        ProviderTask(id=item.id, title=item.title, section_label=task_list.label, section_id=task_list.id)
        for task_list, item in pairs
    ]


def _groups_from_copy(child: ChildConfig) -> list[TaskGroup]:
    with task_lists.open_session() as db:
        return [
            TaskGroup(id=lst.id, label=lst.label, title=lst.google_title or lst.label)
            for lst in task_lists.lists_for_child(db, child.id)
        ]


# --- The Google connection, as the kiosk's pop-up needs it (ADR-0063, section 5) -------------

_FAILURE_STATES = ("token_missing", "token_invalid", "api_disabled", "unreachable")
# Setup problems no retry will fix: shown at once. A passing outage only after a while.
_SETUP_FAILURES = ("token_missing", "token_invalid", "api_disabled")
ALERT_AFTER = timedelta(minutes=10)


class _ConnectionTracker:
    """The last poll's verdict per token file, in memory: a restart forgets it, and the next
    poll finds it again."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: dict[str, tuple[str, datetime | None]] = {}

    def ok(self, token_file: str) -> None:
        with self._lock:
            self._state[token_file] = ("ok", None)

    def failed(self, token_file: str, state: str) -> None:
        with self._lock:
            previous = self._state.get(token_file)
            since = previous[1] if previous is not None and previous[1] is not None else datetime.now(UTC)
            self._state[token_file] = (state, since)

    def failing(self, token_file: str) -> bool:
        with self._lock:
            entry = self._state.get(token_file)
        return entry is not None and entry[0] != "ok"

    def status(self, token_file: str) -> tuple[str, datetime | None] | None:
        with self._lock:
            return self._state.get(token_file)

    def clear(self) -> None:
        with self._lock:
            self._state.clear()


_connections = _ConnectionTracker()
# When each child's full copy last ran (ADR-0063): every poll copies today's lists, and a pass
# over every list runs at most this often, to keep the Tasks API calls down.
_FULL_COPY_EVERY_SECONDS = 600
_copied_at: dict[str, datetime] = {}
_full_copy_tried: dict[str, float] = {}


def _full_copy_due(child_id: str) -> bool:
    now = time.monotonic()
    last = _full_copy_tried.get(child_id)
    if last is not None and now - last < _FULL_COPY_EVERY_SECONDS:
        return False
    _full_copy_tried[child_id] = now  # tried, even if it then fails: no retry on every poll
    return True


def copied_at(child_id: str) -> datetime | None:
    """When this child's full copy of Google last succeeded, since the backend started."""
    return _copied_at.get(child_id)


def google_connection(child: ChildConfig) -> dict | None:
    """What the kiosk needs for its pop-up (ADR-0063): None while Google answers (or isn't the
    source); else the failure, since when, and whether it's time to tell a parent."""
    if not isinstance(get_task_provider(child), GoogleTasksProvider):
        return None
    entry = _connections.status(child.token_file)
    if entry is None or entry[0] == "ok":
        return None
    state, since = entry
    since = since or datetime.now(UTC)
    alert = state in _SETUP_FAILURES or datetime.now(UTC) - since >= ALERT_AFTER
    return {"state": state, "failing_since": since.isoformat(), "alert": alert}


# The demo child's tasks (ADR-0056), in the household language: ids stay the same whatever the
# language, so switching it in Admin doesn't turn a ticked task back into a new one.
_DEMO_TASKS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "fr": ("Le matin", [("demo-teeth", "Se brosser les dents 🪥"), ("demo-dress", "S'habiller 👕"),
                        ("demo-bag", "Préparer son cartable 🎒")]),
    "en": ("Morning", [("demo-teeth", "Brush your teeth 🪥"), ("demo-dress", "Get dressed 👕"),
                       ("demo-bag", "Pack your school bag 🎒")]),
    "de": ("Morgens", [("demo-teeth", "Zähne putzen 🪥"), ("demo-dress", "Anziehen 👕"),
                       ("demo-bag", "Schulranzen packen 🎒")]),
    "nl": ("Ochtend", [("demo-teeth", "Tanden poetsen 🪥"), ("demo-dress", "Aankleden 👕"),
                       ("demo-bag", "Boekentas maken 🎒")]),
}


class DemoTaskProvider:
    """The DEMO_MODE sample tasks (ADR-0056; ADR-0044's step 2, "a second, built-in
    provider"). Same three tasks every day, nothing to write back to."""

    def list_tasks(self, child: ChildConfig, today: date) -> list[ProviderTask]:
        label, tasks = _DEMO_TASKS.get(self._language(), _DEMO_TASKS["en"])
        return [ProviderTask(id=task_id, title=title, section_label=label, section_id="demo-morning")
                for task_id, title in tasks]

    def complete(self, child: ChildConfig, task: ProviderTask) -> None:
        return None

    def reopen(self, child: ChildConfig, task_id: str) -> None:
        return None

    def diagnostics(self, child: ChildConfig) -> list[ListIssue]:
        return []

    def list_groups(self, child: ChildConfig) -> list[TaskGroup]:
        label, _ = _DEMO_TASKS.get(self._language(), _DEMO_TASKS["en"])
        return [TaskGroup(id="demo-morning", label=label, title=label)]

    def setup_status(self, child: ChildConfig, today: date) -> dict:
        return {"state": "ok", "match_rule": child.name, "lists_seen": [], "matched_lists": [], "closest": None}

    @staticmethod
    def _language() -> str:
        from app.db.session import SessionLocal
        from app.services.language import get_language

        try:
            with SessionLocal() as db:
                return get_language(db)
        except Exception:  # noqa: BLE001 - demo titles in English beat a failed poll
            return "en"


# Installed explicitly (DEMO_MODE's provider; tests), it wins. Otherwise the child's own
# source decides, read on every call so a switch in Admin applies at the next poll.
_provider: TaskProvider | None = None
_google = GoogleTasksProvider()
_builtin = BuiltInTaskProvider()


def current_source(child_id: str) -> str:
    """"google" or "builtin", for this child (ADR-0063). Google if the setting can't be read, as before it
    existed."""
    try:
        with task_lists.open_session() as db:
            return task_lists.get_source(db, child_id)
    except Exception:
        logger.exception("Could not read the task source setting; using Google Tasks")
        return "google"


def provider_for_source(source: str) -> TaskProvider:
    return _builtin if source == "builtin" else _google


def get_task_provider(child: ChildConfig) -> TaskProvider:
    """The task provider for this child: the one installed, else the child's own source."""
    if _provider is not None:
        return _provider
    return provider_for_source(current_source(child.id))


def show_demo(on: bool) -> None:
    """The sample child's tasks while it is the only one (ADR-0056); gone with the first real child."""
    global _provider
    if on:
        _provider = DemoTaskProvider()
    elif isinstance(_provider, DemoTaskProvider):
        _provider = None


def set_task_provider(provider: TaskProvider) -> None:
    """Installs `provider` as the one `get_task_provider()` returns from now on.

    A real caller for this is a future setting that picks a provider at start-up (ADR-0044
    step 2), which has no "restore it afterwards" need. Tests instead monkeypatch this
    module's `_provider` directly, for the automatic teardown that gives them.
    """
    global _provider
    _provider = provider
