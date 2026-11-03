"""The seam between the task/coin core and whichever system supplies tasks (ADR-0044, step 1).

`services/tasks.py` no longer knows anything Google-shaped: it asks a `TaskProvider` for a
child's tasks, tells it when one is completed or reopened, and asks it for diagnostics. Today
there is exactly one implementation, `GoogleTasksProvider`, wrapping `gtasks_sync.py` — every
Google Tasks idea (the DAYCODE weekday convention, ADR-0019; the time-of-day hint in a task's
own title, ADR-0009; one OAuth token shared by several children) stays inside that pair of
files, or in `services/tasks.py` itself where it is genuinely provider-independent (the time
hint is parsed from `ProviderTask.title`, which any provider supplies).

Deliberately NOT done here (see ADR-0044's "Costs and risks"): `ChildConfig` still carries
Google-specific fields (`task_list_prefix`, `credentials_file`, `token_file`) that a provider is
free to ignore, and only one provider is ever installed at a time — a second implementation and
moving those fields out are later steps of the same ADR, not this one.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.core.config import ChildConfig
from app.services.gtasks_sync import (
    build_service_for_token,
    complete_google_task,
    fetch_task_lists_for_token,
    fetch_tasks_for_token,
    uncomplete_google_task,
)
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


@dataclass(frozen=True)
class ListIssue:
    """Something about a child's own setup worth telling a parent about — the Google Tasks
    list-title convention (ADR-0019) today. A provider with nothing to say returns none."""

    list_title: str
    reason: str
    suggestion: str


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


class GoogleTasksProvider:
    """The only implementation so far. A thin reshaping: every Google Tasks call still goes
    through `gtasks_sync.py`, unchanged.
    """

    def list_tasks(self, child: ChildConfig, today: date) -> list[ProviderTask]:
        tasks_by_child = fetch_tasks_for_token(child.token_file, [child], today)
        return self._to_provider_tasks(tasks_by_child, child.id)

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
        matched_lists = fetch_task_lists_for_token(child.token_file, [child]).get(child.id, [])
        issues = []
        for task_list in matched_lists:
            issue = diagnose_list_title(task_list["title"], child.name)
            if issue is not None:
                issues.append(
                    ListIssue(list_title=task_list["title"], reason=issue.reason, suggestion=issue.suggestion)
                )
        return issues

    def list_groups(self, child: ChildConfig) -> list[TaskGroup]:
        matched_lists = fetch_task_lists_for_token(child.token_file, [child]).get(child.id, [])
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


_provider: TaskProvider = GoogleTasksProvider()


def get_task_provider() -> TaskProvider:
    """The task provider currently in use. Exactly one exists today."""
    return _provider


def set_task_provider(provider: TaskProvider) -> None:
    """Installs `provider` as the one `get_task_provider()` returns from now on.

    A real caller for this is a future setting that picks a provider at start-up (ADR-0044
    step 2), which has no "restore it afterwards" need. Tests instead monkeypatch this
    module's `_provider` directly, for the automatic teardown that gives them.
    """
    global _provider
    _provider = provider
