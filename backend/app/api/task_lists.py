"""Admin → Listes (ADR-0063): each child's source of truth, switching it, and editing built-in lists.

Errors travel as codes Admin translates (ADR-0051): `{"detail": {"code": ...}}`.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.db.session import get_db
from app.services import task_lists, task_provider
from app.services.gtasks_sync import (
    connection_state,
    create_google_list,
    fetch_child_lists_with_tasks,
)
from app.services.pause import pause

logger = logging.getLogger("uvicorn.error")
router = APIRouter(tags=["task-lists"])


def _real_child(child_id: str) -> ChildConfig:
    for child in settings.children:
        if child.id == child_id and not child.is_demo:
            return child
    raise HTTPException(status_code=422, detail={"code": "unknown_child"})


def _error(exc: task_lists.TaskListError) -> HTTPException:
    if isinstance(exc, task_lists.NotFoundError):
        status = 404
    elif isinstance(exc, task_lists.ReadOnlyError):
        status = 409
    else:
        status = 422
    return HTTPException(status_code=status, detail={"code": exc.code})


def _iso(moment: datetime | None) -> str | None:
    return moment.astimezone(UTC).isoformat() if moment is not None else None


def _refresh_copy(child: ChildConfig) -> None:
    """A full copy of the child's Google lists now, best-effort: right after a switch, so Admin and
    the kiosk don't wait for the next pass."""
    try:
        lists = fetch_child_lists_with_tasks(child.token_file, child)
        with task_lists.open_session() as db:
            task_lists.mirror_all(db, child.id, lists)
        task_provider._copied_at[child.id] = datetime.now(UTC)
    except Exception:
        logger.exception("Could not copy the Google Tasks lists of %s", child.id)


# --- The source ------------------------------------------------------------------------------


class ChildIn(BaseModel):
    child_id: str


class SourceIn(ChildIn):
    source: str
    # Only for "google": what happens to the lists made in Kids-TaDa (ADR-0063, section 4).
    builtin_lists: str = "create_in_google"


@router.get("/admin/task-source")
def read_source(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    view = task_lists.admin_view(db)

    def count(child_id: str, **values) -> int:
        return sum(1 for lst in view if lst["child_id"] == child_id and all(lst[k] == v for k, v in values.items()))

    return {
        "children": [
            {
                "id": c.id, "name": c.name, "color": c.color,
                "source": task_lists.get_source(db, c.id),
                "has_google_token": bool(c.token_file),
                "google_connection": task_provider.google_connection(c),
                "copied_at": _iso(task_provider.copied_at(c.id)),
                "builtin_only_lists": count(c.id, origin="builtin", set_aside=False),
                "set_aside_lists": count(c.id, set_aside=True),
                "copied_lists": count(c.id, origin="google", set_aside=False),
            }
            for c in settings.children
        ],
    }


def _google_state(child: ChildConfig) -> str:
    return connection_state(child.token_file) if child.token_file else "token_missing"


@router.post("/admin/task-source/check-google")
def check_google(payload: ChildIn) -> dict:
    child = _real_child(payload.child_id)
    state = pause.once(("google", child.token_file), lambda: _google_state(child))
    return {"ok": state == "ok", "state": state}


@router.put("/admin/task-source")
def write_source(payload: SourceIn, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    if payload.source not in task_lists.SOURCES:
        raise HTTPException(status_code=422, detail={"code": "invalid_source"})
    child = _real_child(payload.child_id)
    if payload.source == task_lists.get_source(db, child.id):
        return {"source": payload.source}
    state = _google_state(child)
    if payload.source == "builtin":
        # The freshest copy possible before it becomes the lists, when Google still answers.
        if state == "ok":
            _refresh_copy(child)
        return task_lists.switch_to_builtin(db, child.id)

    if state != "ok":
        raise HTTPException(status_code=409, detail={"code": "google_not_working", "state": state})

    def create_in_google(child: ChildConfig, title: str, task_titles: list[str]) -> str:
        return create_google_list(child.token_file, title, task_titles)

    try:
        result = task_lists.switch_to_google(db, child.id, payload.builtin_lists, create_in_google)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    except Exception as exc:
        logger.exception("Could not create the built-in lists in Google Tasks")
        db.rollback()
        raise HTTPException(status_code=502, detail={"code": "google_create_failed"}) from exc
    _refresh_copy(child)
    pause.forget()  # the lists just made in Google show at once
    return result


# --- Lists and tasks ---------------------------------------------------------------------------


class ListIn(BaseModel):
    child_id: str
    label: str
    days: str = task_lists.ALL_DAYS


class ListPatch(BaseModel):
    label: str | None = None
    days: str | None = None
    child_id: str | None = None


class OrderIn(BaseModel):
    ids: list[str]
    child_id: str | None = None


class ItemIn(BaseModel):
    title: str
    time: str | None = None


class ItemPatch(BaseModel):
    title: str | None = None
    time: str | None = None


@router.get("/admin/task-lists")
def read_lists(db: Session = Depends(get_db)) -> dict:  # noqa: B008
    return {"lists": task_lists.admin_view(db)}


@router.post("/admin/task-lists", status_code=201)
def create_list(payload: ListIn, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    try:
        row = task_lists.create_list(db, payload.child_id, payload.label, payload.days)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    return {"id": row.id}


@router.patch("/admin/task-lists/{list_id}")
def update_list(list_id: str, payload: ListPatch, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    try:
        row = task_lists.update_list(db, list_id, label=payload.label, days=payload.days, child_id=payload.child_id)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    return {"id": row.id}  # a list handed over to another child can get a new id


@router.delete("/admin/task-lists/{list_id}", status_code=204)
def delete_list(list_id: str, db: Session = Depends(get_db)) -> Response:  # noqa: B008
    try:
        task_lists.delete_list(db, list_id)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    return Response(status_code=204)


@router.put("/admin/task-lists/order")
def reorder_lists(payload: OrderIn, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    try:
        task_lists.reorder_lists(db, payload.child_id or "", payload.ids)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    return {"ids": payload.ids}


@router.post("/admin/task-lists/{list_id}/items", status_code=201)
def create_item(list_id: str, payload: ItemIn, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    try:
        row = task_lists.create_item(db, list_id, payload.title, payload.time)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    return {"id": row.id}


@router.put("/admin/task-lists/{list_id}/items/order")
def reorder_items(list_id: str, payload: OrderIn, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    try:
        task_lists.reorder_items(db, list_id, payload.ids)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    return {"ids": payload.ids}


@router.patch("/admin/task-items/{item_id}")
def update_item(item_id: str, payload: ItemPatch, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    changes = {}
    if payload.title is not None:
        changes["title"] = payload.title
    if "time" in payload.model_fields_set:  # an explicit null clears the time
        changes["time"] = payload.time
    try:
        task_lists.update_item(db, item_id, **changes)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    return {"id": item_id}


@router.delete("/admin/task-items/{item_id}", status_code=204)
def delete_item(item_id: str, db: Session = Depends(get_db)) -> Response:  # noqa: B008
    try:
        task_lists.delete_item(db, item_id)
    except task_lists.TaskListError as exc:
        raise _error(exc) from exc
    return Response(status_code=204)
