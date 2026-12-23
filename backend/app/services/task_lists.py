"""Task lists in Kids-TaDa's own database (ADR-0063): the built-in lists, and the local copy
of Google Tasks.

Each child has their own source of truth (`task_source_settings`, one row per child):

* **google** — Google Tasks is the master. Every poll copies what it read into `task_lists`
  / `task_items` (`mirror_today`), and a full pass every few minutes copies the lists not
  active today too (`mirror_all`). The copy keeps Google's own ids, so nothing needs
  translating when the child switches to built-in lists.
* **builtin** — the same tables are the lists, edited in Admin → Listes. Nothing goes to
  Google.

Nothing here talks to Google: `task_provider.py` does the reading, and the one write (a
built-in list handed over to Google on a switch) comes in as a function.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.db.session import SessionLocal
from app.models import ScreenTimeRule, TaskItem, TaskList, TaskSourceSettings
from app.utils import extract_time_hint, parse_list_title

logger = logging.getLogger("uvicorn.error")

SOURCES = ("google", "builtin")
BUILTIN_LISTS_CHOICES = ("create_in_google", "keep_aside")
ALL_DAYS = "1111111"
_HOUSEHOLD_ID = "global"  # the one row there was when the source was the household's
_MAX_TEXT = 200
_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
# French initials, as the ADR-0019 suggestions already use (parse_day_code reads both).
_DAY_LETTERS = "LMMJVSD"


class TaskListError(Exception):
    """A request the lists can't take; `code` is what Admin translates."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class NotFoundError(TaskListError):
    def __init__(self) -> None:
        super().__init__("not_found")


class ReadOnlyError(TaskListError):
    """This child's lists come from Google Tasks: they are edited there (ADR-0063)."""

    def __init__(self) -> None:
        super().__init__("google_is_the_source")


def open_session() -> Session:
    """The providers' own session: they are called without one. Tests point `SessionLocal`
    in this module at an in-memory database."""
    return SessionLocal()


def _now() -> datetime:
    # Naive UTC, like every other timestamp column (SQLite has no time zone type).
    return datetime.now(UTC).replace(tzinfo=None)


# How the id of a list or a task made in Kids-TaDa starts. Google's ids never look like that.
OWN_ID = "kt-"


def _new_id() -> str:
    return f"{OWN_ID}{uuid.uuid4().hex[:16]}"


# --- The source of truth -----------------------------------------------------------------


def get_source(db: Session, child_id: str) -> str:
    """This child's own source. Google needs a Google connection chosen for the child (Admin → Système →
    Enfants): without one it is always Kids-TaDa's lists."""
    has_google = any(c.id == child_id and c.token_file for c in settings.children)
    row = db.get(TaskSourceSettings, child_id)
    if row is not None and row.source == "google" and not has_google:
        switch_to_builtin(db, child_id)  # its connection was taken away: carry on with the copy
        return "builtin"
    if row is not None and row.source in SOURCES:
        return row.source
    # Never chosen for this child. One choice used to count for everybody: "builtin" still does.
    household = db.get(TaskSourceSettings, _HOUSEHOLD_ID)
    if household is not None and household.source == "builtin":
        return "builtin"
    return "google" if has_google else "builtin"


def _set_source(db: Session, child_id: str, source: str) -> None:
    row = db.get(TaskSourceSettings, child_id)
    if row is None:
        db.add(TaskSourceSettings(id=child_id, source=source, changed_at=_now()))
    elif row.source != source:
        row.source = source
        row.changed_at = _now()


def _require_builtin(db: Session, child_id: str) -> None:
    if get_source(db, child_id) != "builtin":
        raise ReadOnlyError()
    # Kept from the first change on: a Google connection added later must not replace these lists.
    _set_source(db, child_id, "builtin")


# --- Small value rules ---------------------------------------------------------------------


def days_from_weekdays(weekdays: Iterable[int]) -> str:
    """>>> days_from_weekdays({0, 1, 3, 4})
    '1101100'
    """
    active = set(weekdays)
    return "".join("1" if i in active else "0" for i in range(7))


def day_code(days: str) -> str:
    """The ADR-0019 code for a list's days, for its Google title.

    >>> day_code('1101100')
    'LM-JV--'
    """
    return "".join(letter if flag == "1" else "-" for letter, flag in zip(_DAY_LETTERS, days, strict=True))


def _clean_days(days: str) -> str:
    if not isinstance(days, str) or len(days) != 7 or set(days) - {"0", "1"}:
        raise TaskListError("invalid_days")
    return days


def _clean_text(text: str, code: str) -> str:
    text = (text or "").strip()
    if not text or len(text) > _MAX_TEXT:
        raise TaskListError(code)
    return text


def clean_time(time: str | None) -> str | None:
    """"7:30" -> "07:30"; empty -> None.

    >>> clean_time("7:30"), clean_time(""), clean_time(None)
    ('07:30', None, None)
    """
    if time is None or not time.strip():
        return None
    match = _TIME_RE.match(time.strip())
    if not match:
        raise TaskListError("invalid_time")
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def _child(child_id: str) -> ChildConfig:
    for child in settings.children:
        if child.id == child_id:
            return child
    raise TaskListError("unknown_child")


# --- Reading -----------------------------------------------------------------------------


def lists_for_child(db: Session, child_id: str) -> list[TaskList]:
    """The child's lists as the kiosk sees them: not deleted, not set aside, in order."""
    return (
        db.query(TaskList)
        .filter(TaskList.child_id == child_id, TaskList.deleted_at.is_(None), TaskList.set_aside.is_(False))
        .order_by(TaskList.position, TaskList.id)
        .all()
    )


def _items_by_list(db: Session, lists: list[TaskList]) -> dict[str, list[TaskItem]]:
    list_ids = [lst.id for lst in lists]
    sources = {child_id: get_source(db, child_id) for child_id in {lst.child_id for lst in lists}}
    from_google = {lst.id for lst in lists if lst.origin == "google" and sources[lst.child_id] == "google"}
    found: dict[str, list[TaskItem]] = {list_id: [] for list_id in list_ids}
    if not list_ids:
        return found
    rows = (
        db.query(TaskItem)
        .filter(TaskItem.list_id.in_(list_ids), TaskItem.deleted_at.is_(None))
        .order_by(TaskItem.position, TaskItem.id)
    )
    for row in rows:
        # Added here to a list of Google's: it isn't in Google, so it waits for Kids-TaDa's lists.
        if row.list_id in from_google and row.id.startswith(OWN_ID):
            continue
        found[row.list_id].append(row)
    return found


def tasks_on(db: Session, child_id: str, weekday: int) -> list[tuple[TaskList, TaskItem]]:
    """Every (list, task) pair this child has on that weekday, lists then tasks in order."""
    lists = [lst for lst in lists_for_child(db, child_id) if lst.days[weekday] == "1"]
    items = _items_by_list(db, lists)
    return [(lst, item) for lst in lists for item in items[lst.id]]


def has_lists(db: Session, child_id: str) -> bool:
    return bool(lists_for_child(db, child_id))


def admin_view(db: Session) -> list[dict]:
    """Every list that isn't deleted, set-aside ones included (flagged), with its tasks."""
    lists = (
        db.query(TaskList)
        .filter(TaskList.deleted_at.is_(None))
        .order_by(TaskList.child_id, TaskList.position, TaskList.id)
        .all()
    )
    items = _items_by_list(db, lists)
    return [
        {
            "id": lst.id, "child_id": lst.child_id, "label": lst.label, "days": lst.days,
            "position": lst.position, "origin": lst.origin, "google_title": lst.google_title,
            "set_aside": lst.set_aside,
            "items": [
                {"id": i.id, "title": i.title, "time": i.time, "position": i.position}
                for i in items[lst.id]
            ],
        }
        for lst in lists
    ]


# --- The local copy of Google (ADR-0063, section 2) ------------------------------------------


def _assign(row, **values) -> bool:
    changed = False
    for key, value in values.items():
        if getattr(row, key) != value:
            setattr(row, key, value)
            changed = True
    return changed


def _google_shape(title: str) -> tuple[str, str]:
    """(label, days) for a Google list title: the DAYCODE becomes the seven day flags, the
    label the name. A list without the code (older prefix matching) is shown every day."""
    parsed = parse_list_title(title)
    if parsed is None:
        return title, ALL_DAYS
    return parsed[2], days_from_weekdays(parsed[1])


def _copy_list(db: Session, child_id: str, list_id: str, title: str, position: int | None) -> None:
    label, days = _google_shape(title)
    values = {"child_id": child_id, "label": label, "days": days, "origin": "google",
              "google_title": title, "set_aside": False, "deleted_at": None}
    if position is not None:
        values["position"] = position
    row = db.get(TaskList, list_id)
    if row is None:
        if position is None:
            values["position"] = _next_list_position(db, child_id)
        db.add(TaskList(id=list_id, updated_at=_now(), **values))
    elif _assign(row, **values):
        row.updated_at = _now()


def _copy_items(db: Session, list_id: str, tasks: list[dict]) -> None:
    # Google's own order: its `position` strings sort as numbers do (zero-padded).
    ordered = [task for _, task in sorted(enumerate(tasks), key=lambda p: (p[1].get("position") or "", p[0]))]
    seen = set()
    for position, task in enumerate(ordered):
        seen.add(task["id"])
        values = {"list_id": list_id, "title": task.get("title") or "", "position": position,
                  "deleted_at": None}
        row = db.get(TaskItem, task["id"])
        if row is None:
            db.add(TaskItem(id=task["id"], updated_at=_now(), **values))
        elif _assign(row, **values):
            row.updated_at = _now()
    for row in db.query(TaskItem).filter(TaskItem.list_id == list_id, TaskItem.deleted_at.is_(None)):
        if row.id not in seen and not row.id.startswith(OWN_ID):
            row.deleted_at = _now()


def mirror_today(db: Session, child_id: str, google_tasks: list[dict]) -> None:
    """Each poll: the lists just read (today's), with all their tasks. A list it didn't read
    is left alone — only `mirror_all` knows whether it's gone."""
    by_list: dict[str, tuple[str, list[dict]]] = {}
    for task in google_tasks:
        title = task.get("_list_title") or task.get("_list_label") or ""
        by_list.setdefault(task["_list_id"], (title, []))[1].append(task)
    for list_id, (title, tasks) in by_list.items():
        _copy_list(db, child_id, list_id, title, None)
        _copy_items(db, list_id, tasks)
    db.commit()


def mirror_all(db: Session, child_id: str, google_lists: list[dict]) -> None:
    """The full pass: every list matched to the child, in Google's order. A copied list that
    is no longer there is marked deleted, never removed."""
    seen = set()
    for position, google_list in enumerate(google_lists):
        seen.add(google_list["id"])
        _copy_list(db, child_id, google_list["id"], google_list["title"], position)
        _copy_items(db, google_list["id"], google_list.get("tasks", []))
    stale = db.query(TaskList).filter(
        TaskList.child_id == child_id, TaskList.origin == "google", TaskList.deleted_at.is_(None),
        TaskList.set_aside.is_(False),
    )
    for row in stale:
        if row.id not in seen:
            row.deleted_at = _now()
    db.commit()


# --- Editing built-in lists (ADR-0063, sections 3 and 6) ---------------------------------------


def _next_list_position(db: Session, child_id: str) -> int:
    positions = [lst.position for lst in lists_for_child(db, child_id)]
    return max(positions, default=-1) + 1


def _visible_list(db: Session, list_id: str) -> TaskList:
    row = db.get(TaskList, list_id)
    if row is None or row.deleted_at is not None:
        raise NotFoundError()
    return row


def _editable_item(db: Session, item_id: str) -> TaskItem:
    row = db.get(TaskItem, item_id)
    if row is None or row.deleted_at is not None:
        raise NotFoundError()
    _require_builtin(db, _visible_list(db, row.list_id).child_id)
    return row


def create_list(db: Session, child_id: str, label: str, days: str = ALL_DAYS) -> TaskList:
    _child(child_id)
    _require_builtin(db, child_id)
    row = TaskList(
        id=_new_id(), child_id=child_id, label=_clean_text(label, "invalid_label"),
        days=_clean_days(days), position=_next_list_position(db, child_id), origin="builtin",
        updated_at=_now(),
    )
    db.add(row)
    db.commit()
    return row


def update_list(
    db: Session, list_id: str, *, label: str | None = None, days: str | None = None,
    child_id: str | None = None,
) -> TaskList:
    row = _visible_list(db, list_id)
    _require_builtin(db, row.child_id)
    if child_id is not None and child_id != row.child_id:
        _child(child_id)
        _require_builtin(db, child_id)
        row = _hand_over(db, row, child_id)
    if label is not None:
        row.label = _clean_text(label, "invalid_label")
    if days is not None:
        row.days = _clean_days(days)
    row.updated_at = _now()
    db.commit()
    return row


def _hand_over(db: Session, row: TaskList, child_id: str) -> TaskList:
    """The list becomes another child's. One that came from Google is copied under ids of our own:
    with its Google ids, the first child going back to Google would take it away again."""
    position = _next_list_position(db, child_id)
    if row.origin != "google":
        row.child_id, row.position = child_id, position
        return row
    copy = TaskList(id=_new_id(), child_id=child_id, label=row.label, days=row.days, position=position,
                    origin="builtin", updated_at=_now())
    db.add(copy)
    for item in _items_by_list(db, [row])[row.id]:
        db.add(TaskItem(id=_new_id(), list_id=copy.id, title=item.title, time=item.time,
                        position=item.position, updated_at=_now()))
    row.deleted_at = _now()
    return copy


def delete_list(db: Session, list_id: str) -> None:
    row = _visible_list(db, list_id)
    _require_builtin(db, row.child_id)
    row.deleted_at = _now()
    db.commit()


def reorder_lists(db: Session, child_id: str, ids: list[str]) -> None:
    """Puts these lists of one child in this order (drag and drop, or up/down)."""
    _require_builtin(db, child_id)
    rows = {lst.id: lst for lst in lists_for_child(db, child_id)}
    if set(ids) != set(rows) or len(ids) != len(rows):
        raise TaskListError("invalid_order")
    for position, list_id in enumerate(ids):
        rows[list_id].position = position
    db.commit()


def create_item(db: Session, list_id: str, title: str, time: str | None = None) -> TaskItem:
    task_list = _visible_list(db, list_id)
    _require_builtin(db, task_list.child_id)
    existing = _items_by_list(db, [task_list])[list_id]
    row = TaskItem(
        id=_new_id(), list_id=list_id, title=_clean_text(title, "invalid_title"), time=clean_time(time),
        position=max((i.position for i in existing), default=-1) + 1, updated_at=_now(),
    )
    db.add(row)
    db.commit()
    return row


_UNSET = object()


def update_item(db: Session, item_id: str, *, title: str | None = None, time=_UNSET) -> TaskItem:
    row = _editable_item(db, item_id)
    if title is not None:
        row.title = _clean_text(title, "invalid_title")
    if time is not _UNSET:
        row.time = clean_time(time)
    row.updated_at = _now()
    db.commit()
    return row


def delete_item(db: Session, item_id: str) -> None:
    _editable_item(db, item_id).deleted_at = _now()
    db.commit()


def reorder_items(db: Session, list_id: str, ids: list[str]) -> None:
    task_list = _visible_list(db, list_id)
    _require_builtin(db, task_list.child_id)
    rows = {item.id: item for item in _items_by_list(db, [task_list])[list_id]}
    if set(ids) != set(rows) or len(ids) != len(rows):
        raise TaskListError("invalid_order")
    for position, item_id in enumerate(ids):
        rows[item_id].position = position
    db.commit()


# --- Switching (ADR-0063, section 4) ---------------------------------------------------------


def switch_to_builtin(db: Session, child_id: str) -> dict:
    """Takes the local copy over as it is: same ids, so ticks, coins, history and screen-time
    rules carry over. Lists set aside on an earlier switch to Google come back."""
    restored = 0
    for row in db.query(TaskList).filter(
        TaskList.child_id == child_id, TaskList.set_aside.is_(True), TaskList.deleted_at.is_(None)
    ):
        row.set_aside = False
        restored += 1
    _set_source(db, child_id, "builtin")
    db.commit()
    return {"source": "builtin", "restored": restored}


def builtin_only_lists(db: Session, child_id: str) -> list[TaskList]:
    """The child's lists that exist only in Kids-TaDa: made in Admin, never in Google."""
    return (
        db.query(TaskList)
        .filter(TaskList.child_id == child_id, TaskList.origin == "builtin",
                TaskList.deleted_at.is_(None), TaskList.set_aside.is_(False))
        .order_by(TaskList.position)
        .all()
    )


def google_list_title(child: ChildConfig, task_list: TaskList) -> str:
    """The ADR-0019 title a built-in list gets in Google, so the copy reads it back as the
    same child, days and name."""
    name = child.task_list_prefix.strip().rstrip("-").strip() or child.name
    return f"{day_code(task_list.days)} - {name} - {task_list.label}"


def google_task_title(item: TaskItem) -> str:
    """A task's title for Google, its time written in (ADR-0009), unless it already has one.

    >>> google_task_title(TaskItem(title="Brush teeth", time="07:30"))
    'Brush teeth à 7h30'
    >>> google_task_title(TaskItem(title="Bed", time="20:00"))
    'Bed à 20h'
    """
    if not item.time or extract_time_hint(item.title) is not None:
        return item.title
    hour, minute = (int(part) for part in item.time.split(":"))
    return f"{item.title} à {hour}h{minute:02d}" if minute else f"{item.title} à {hour}h"


def _rekey_rules(db: Session, old_id: str, new_id: str) -> None:
    """Screen-time rules (ADR-0046) follow a list to its new Google id."""
    for rule in db.query(ScreenTimeRule):
        if rule.task_list_id == old_id:
            rule.task_list_id = new_id
        if rule.extra_task_lists and old_id in rule.extra_task_lists:
            extra = json.loads(rule.extra_task_lists)
            for entry in extra:
                if entry.get("id") == old_id:
                    entry["id"] = new_id
            rule.extra_task_lists = json.dumps(extra)


def switch_to_google(
    db: Session, child_id: str, builtin_lists: str, create_in_google: Callable[[ChildConfig, str, list[str]], str],
) -> dict:
    """Google becomes this child's source again. The caller has already checked the connection.

    Lists made in Kids-TaDa are either created in Google (`create_in_google(child, title,
    task_titles)` returns the new list id; screen-time rules follow it) or set aside. Each
    created list is committed on its own, so a failure halfway leaves no list created twice
    on a retry; the source only changes once every list is dealt with.

    Lists that came from Google are set aside too, and the copy made right after brings back each
    one Google still has, in Google's version. One it no longer has stays aside instead of being
    lost: it is there again with Kids-TaDa's lists. The same goes for tasks added here to a list of
    Google's (`_items_by_list`).
    """
    if builtin_lists not in BUILTIN_LISTS_CHOICES:
        raise TaskListError("invalid_choice")
    child = _child(child_id)
    created = set_aside = 0
    for task_list in builtin_only_lists(db, child_id):
        if builtin_lists == "keep_aside":
            task_list.set_aside = True
            set_aside += 1
            db.commit()
            continue
        items = _items_by_list(db, [task_list])[task_list.id]
        new_id = create_in_google(child, google_list_title(child, task_list), [google_task_title(i) for i in items])
        _rekey_rules(db, task_list.id, new_id)
        task_list.deleted_at = _now()
        db.commit()
        created += 1
    for row in db.query(TaskList).filter(
        TaskList.child_id == child_id, TaskList.origin == "google", TaskList.deleted_at.is_(None)
    ):
        row.set_aside = True
    _set_source(db, child_id, "google")
    db.commit()
    return {"source": "google", "created": created, "set_aside": set_aside}
