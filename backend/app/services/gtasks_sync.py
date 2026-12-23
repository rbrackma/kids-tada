"""Polls Google Tasks lists and maps them to children by configured title prefix.

The Google-specific machinery behind `GoogleTasksProvider` (`task_provider.py`, ADR-0044) —
nothing above that class talks to this module directly any more.
"""
import difflib
import logging
import threading
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import ChildConfig, resolve_secret_file, settings
from app.services.google_token import load_token
from app.utils import parse_list_title

logger = logging.getLogger("uvicorn.error")
GOOGLE_TASKS_SCOPE = "https://www.googleapis.com/auth/tasks"


def _credentials(path: Path) -> Credentials:
    return Credentials.from_authorized_user_info(load_token(path), [GOOGLE_TASKS_SCOPE])


def validate_google_tasks_access(token_file: str) -> None:
    path = resolve_secret_file(token_file)
    if path is None:
        logger.error(
            "Google token file %s not found (looked as written and in %s/). See "
            "docs/how-to/get-started.md, step 2.", token_file, settings.secrets_dir,
        )
        return

    try:
        credentials = _credentials(path)
        service = build("tasks", "v1", credentials=credentials, cache_discovery=False)
        service.tasklists().list(maxResults=1).execute()
    except Exception:
        logger.exception("Google Tasks API access failed for %s", path.name)
    else:
        logger.info("Google Tasks API access verified for %s", path.name)


def group_children_by_token(children: list[ChildConfig]) -> dict[str, list[ChildConfig]]:
    children_by_token: dict[str, list[ChildConfig]] = defaultdict(list)
    for child in children:
        children_by_token[child.token_file].append(child)
    return dict(children_by_token)


def _list_matches_child(list_title: str, child: ChildConfig) -> bool:
    """A list belongs to a child either via the "DAYCODE - Childname - Label"
    convention (ADR-0019; child-name segment matched, trimmed, case-insensitive),
    or — for lists not yet renamed to it — the older plain-prefix convention
    still applies.
    """
    parsed = parse_list_title(list_title)
    if parsed is not None:
        configured_name = child.task_list_prefix.strip().rstrip("-").strip()
        return parsed[0].strip().lower() == configured_name.lower()
    return bool(child.task_list_prefix) and list_title.startswith(child.task_list_prefix)


def map_task_lists_to_children(
    children: list[ChildConfig], task_lists: list[dict]
) -> dict[str, list[dict]]:
    return {
        child.id: [
            task_list
            for task_list in task_lists
            if _list_matches_child(task_list["title"], child)
        ]
        for child in children
    }


def _list_all(resource, **kwargs) -> list[dict]:
    items: list[dict] = []
    page_token: str | None = None
    while True:
        request_kwargs = {**kwargs, "maxResults": 100}
        if page_token:
            request_kwargs["pageToken"] = page_token
        response = resource.list(**request_kwargs).execute()
        items.extend(response.get("items", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            return items


def fetch_tasks_for_children(
    service, children: list[ChildConfig], today: date | None = None
) -> dict[str, list[dict]]:
    """Fetch tasks (both pending and completed) from task lists whose titles match
    child prefixes.

    Each task dict is tagged with `_list_label` (the list's freetext label, or
    its raw title if it doesn't follow the "DAYCODE - Childname - Label"
    convention — ADR-0019) — the list is where scheduling now lives, not the
    individual task title — and `_list_id` (the tasklist's own id, needed to
    complete/uncomplete a task via the API).

    A list following the DAYCODE convention is skipped entirely on a day its
    code doesn't mark active (ADR-0019) — Google Tasks has no per-list "which
    days" field of its own, so that filtering happens here. `today` defaults to
    the household's configured local date (tests pass it explicitly for a
    deterministic weekday); lists not in the DAYCODE convention (pre-ADR-0019,
    matched only via the older prefix fallback) carry no day information and
    are included every day, same as before.

    `showCompleted`/`showHidden` are passed explicitly because Google Tasks
    excludes completed tasks from `tasks.list` by default — callers (see
    `app.services.tasks._relevant_google_tasks`) filter back down to what's
    actually relevant to display or act on.
    """
    if today is None:
        today = datetime.now(ZoneInfo(settings.timezone)).date()
    weekday = today.weekday()

    task_lists = _list_all(service.tasklists())
    child_task_lists = map_task_lists_to_children(children, task_lists)
    result: dict[str, list[dict]] = {}
    for child_id, matching_lists in child_task_lists.items():
        tasks: list[dict] = []
        for task_list in matching_lists:
            parsed = parse_list_title(task_list["title"])
            if parsed is not None:
                _, active_days, list_label = parsed
                if weekday not in active_days:
                    continue
            else:
                list_label = task_list["title"]
            for task in _list_all(
                service.tasks(), tasklist=task_list["id"], showCompleted=True, showHidden=True
            ):
                tasks.append({
                    **task,
                    "_list_label": list_label,
                    "_list_id": task_list["id"],
                    # The full title, day code included: what the local copy (ADR-0063)
                    # needs to know the list's days, not only its label.
                    "_list_title": task_list["title"],
                })
        result[child_id] = tasks
    return result


# One Tasks client per token file and per thread, reused across polls instead of rebuilt on
# every one (building parses Google's whole description of the Tasks API, then throws it away).
# Per thread, because the client (httplib2) isn't thread-safe and the backend calls it from
# FastAPI's worker threads and the scheduler. Keyed on the token file's modification time too,
# so a re-authorised token is picked up on the next poll. A thread id the OS reuses after a
# thread ends simply inherits a client no live thread is using any more.
_clients: dict[tuple[int, str], tuple[int | None, object]] = {}
_clients_lock = threading.Lock()


def clear_service_cache() -> None:
    """Forget every thread's clients (tests; never needed in production)."""
    with _clients_lock:
        _clients.clear()


def _build_service(token_file: str):
    # Not found anywhere: left as written, so loading it raises FileNotFoundError, which
    # GoogleTasksProvider turns into an explanation on the kiosk (ADR-0056).
    path = resolve_secret_file(token_file) or Path(token_file)
    try:
        changed = path.stat().st_mtime_ns
    except OSError:
        changed = None
    key = (threading.get_ident(), str(path))
    with _clients_lock:
        cached = _clients.get(key)
    if cached is not None and cached[0] == changed:
        return cached[1]
    credentials = _credentials(path)
    service = build("tasks", "v1", credentials=credentials, cache_discovery=False)
    with _clients_lock:
        _clients[key] = (changed, service)
    return service


def build_service_for_token(token_file: str):
    """Public entry point for callers that need a Tasks service for a one-off
    write (e.g. completing/uncompleting a single task) without fetching every
    task first."""
    return _build_service(token_file)


def fetch_tasks_for_token(
    token_file: str, children: list[ChildConfig], today: date | None = None
) -> dict[str, list[dict]]:
    """`today`, when given, is forwarded to `fetch_tasks_for_children` as-is — this is how
    `TaskProvider.list_tasks` (task_provider.py, ADR-0044) hands down the core's own idea of
    the date instead of leaving it to be recomputed here. Omitted (the default), this behaves
    exactly as before: `fetch_tasks_for_children` computes "now" itself.
    """
    service = _build_service(token_file)
    if today is None:
        return fetch_tasks_for_children(service, children)
    return fetch_tasks_for_children(service, children, today)


def fetch_task_lists_for_token(
    token_file: str, children: list[ChildConfig]
) -> dict[str, list[dict]]:
    """Cheap counterpart to `fetch_tasks_for_token`: only the matching task
    LISTS themselves (id + title), no per-task fetch. Used to check list-title
    compliance (ADR-0019, see `app.utils.diagnose_list_title`) without paying
    for a full tasks fetch. This does cost one extra `tasklists().list()` call
    per poll on top of the one already made inside `fetch_tasks_for_token` —
    accepted as simpler than threading issue-collection through that call, and
    cheap since it's list metadata only (a handful of rows), not tasks.
    """
    service = _build_service(token_file)
    task_lists = _list_all(service.tasklists())
    return map_task_lists_to_children(children, task_lists)


def complete_google_task(service, task_list_id: str, task_id: str) -> dict:
    """Mark one Google Task completed without changing its other fields."""
    return service.tasks().patch(
        tasklist=task_list_id, task=task_id, body={"status": "completed"}
    ).execute()


def uncomplete_google_task(service, task_list_id: str, task_id: str) -> dict:
    """Mark one Google Task not-yet-done again (mirrors a local undo)."""
    return service.tasks().patch(
        tasklist=task_list_id, task=task_id, body={"status": "needsAction"}
    ).execute()

# --- Why a child's column is empty (ADR-0056) -------------------------------------------------

# The most list titles a diagnosis carries: enough to spot "Jon" for "John", short enough for a
# kiosk column.
_MAX_LISTS_SHOWN = 12


def _closest_title(child: ChildConfig, titles: list[str]) -> str | None:
    """The list a parent most likely meant for this child, judged on the title's segments
    (so "MON - Jon - Morning" is compared as "Jon", not as the whole string)."""
    wanted = (child.task_list_prefix.strip().rstrip("-").strip() or child.name).lower()
    best: tuple[float, str] | None = None
    for title in titles:
        for segment in [title, *(s.strip() for s in title.split(" - "))]:
            ratio = difflib.SequenceMatcher(None, wanted, segment.lower()).ratio()
            if best is None or ratio > best[0]:
                best = (ratio, title)
    return best[1] if best is not None and best[0] >= 0.6 else None


def diagnose_lists(child: ChildConfig, task_lists: list[dict], today: date) -> dict:
    """What the kiosk says when a child's column is empty, from the account's task lists —
    with the SAME matching rule the kiosk uses (`_list_matches_child`), so the diagnosis can
    never disagree with what is on screen."""
    titles = [t["title"] for t in task_lists]
    matched = [t for t in titles if _list_matches_child(t, child)]
    match_rule = child.task_list_prefix.strip() or child.name
    if not matched:
        return {
            "state": "no_matching_list", "match_rule": match_rule,
            "lists_seen": titles[:_MAX_LISTS_SHOWN], "matched_lists": [],
            "closest": _closest_title(child, titles),
        }
    weekday = today.weekday()
    active = [t for t in matched if (p := parse_list_title(t)) is None or weekday in p[1]]
    return {
        "state": "ok" if active else "no_list_today", "match_rule": match_rule,
        "lists_seen": [], "matched_lists": matched[:_MAX_LISTS_SHOWN], "closest": None,
    }


def fetch_child_lists_with_tasks(token_file: str, child: ChildConfig) -> list[dict]:
    """Every list matched to `child`, whatever day it is active on, each with all its tasks:
    `[{"id", "title", "tasks": [...]}]`, lists in Google's own order. The full pass behind
    Kids-TaDa's local copy of Google (ADR-0063) — costly (one call per list), so the caller
    runs it only every few minutes, not on every poll."""
    service = _build_service(token_file)
    lists = map_task_lists_to_children([child], _list_all(service.tasklists())).get(child.id, [])
    return [
        {"id": task_list["id"], "title": task_list["title"],
         "tasks": _list_all(service.tasks(), tasklist=task_list["id"], showCompleted=True, showHidden=True)}
        for task_list in lists
    ]


def connection_state(token_file: str) -> str:
    """Whether Google Tasks answers with this token: "ok", or the same failure states the
    kiosk already explains (ADR-0056): token_missing, token_invalid, api_disabled,
    unreachable. Never raises."""
    if resolve_secret_file(token_file) is None:
        return "token_missing"
    try:
        _build_service(token_file).tasklists().list(maxResults=1).execute()
    except RefreshError:
        return "token_invalid"
    except HttpError as exc:
        return "api_disabled" if getattr(exc.resp, "status", None) == 403 else "unreachable"
    except Exception:
        logger.exception("Google Tasks connection check failed")
        return "unreachable"
    return "ok"


def create_google_list(token_file: str, title: str, task_titles: list[str]) -> str:
    """Creates a list in Google Tasks with these tasks, in this order, and returns its new id
    (ADR-0063: a built-in list handed over to Google when the household switches to it).
    Google puts a new task at the top, so they are inserted last first."""
    service = _build_service(token_file)
    created = service.tasklists().insert(body={"title": title}).execute()
    for task_title in reversed(task_titles):
        service.tasks().insert(tasklist=created["id"], body={"title": task_title}).execute()
    return created["id"]


def diagnose_child_setup(child: ChildConfig, today: date) -> dict:
    """The whole chain for one child — token file, Google's answer, list names — as a state
    the kiosk explains in the household language. Never raises."""
    base = {"match_rule": child.task_list_prefix.strip() or child.name,
            "lists_seen": [], "matched_lists": [], "closest": None}
    if resolve_secret_file(child.token_file) is None:
        return {**base, "state": "token_missing"}
    try:
        task_lists = _list_all(_build_service(child.token_file).tasklists())
    except RefreshError:
        return {**base, "state": "token_invalid"}
    except HttpError as exc:
        status = getattr(exc.resp, "status", None)
        return {**base, "state": "api_disabled" if status == 403 else "unreachable"}
    except Exception:
        logger.exception("Could not list Google Tasks lists for %s", child.id)
        return {**base, "state": "unreachable"}
    return diagnose_lists(child, task_lists, today)
