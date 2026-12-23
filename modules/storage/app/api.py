"""The storage container's HTTP surface (ADR-0038).

Everything here is for the parent, and Admin calls it straight from the browser (as it does the
homework and classify modules), so it all lives under `/admin`. Nothing here can change a file:
the module cannot write to the folder it watches, and there is no endpoint that would try.
"""

from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel

from . import service as svc
from .db import Event

router = APIRouter(prefix="/admin", tags=["admin"])

Kind = Literal["new", "updated", "removed"]


class FileEventOut(BaseModel):
    id: int
    child_id: str
    # Where it is, from the child's folder: "maths/cahier cours.docx".
    path: str
    name: str
    # The first folder on the way — for a school folder, the course. Empty at the top level.
    folder: str
    kind: Kind
    size: int | None
    at: datetime


class ChildStatusOut(BaseModel):
    id: str
    name: str
    # The folder name it looks for under the storage root.
    folder: str
    exists: bool
    # False until the folder has been recorded as "already there" (see service.py).
    baselined: bool
    truncated: bool
    files: int
    scanned_at: datetime | None


class ProviderOut(BaseModel):
    provider: str
    scan_seconds: float
    ignore: list[str]
    max_files: int
    keep_days: int
    children: list[ChildStatusOut]


class ScanOut(BaseModel):
    new: int
    updated: int
    removed: int
    children: int


def _service(request: Request) -> svc.WatchService:
    return request.app.state.watch


def _local(request: Request, value: datetime | None) -> datetime | None:
    if value is None:
        return None
    zone = ZoneInfo(request.app.state.settings.timezone)
    return value.replace(tzinfo=UTC).astimezone(zone)


def _event_out(request: Request, event: Event) -> FileEventOut:
    folder, _, _ = event.rel_path.partition("/")
    return FileEventOut(
        id=event.id,
        child_id=event.child_id,
        path=event.rel_path,
        name=event.rel_path.rsplit("/", 1)[-1],
        folder=folder if "/" in event.rel_path else "",
        kind=event.kind,
        size=event.size,
        at=_local(request, event.at),
    )


@router.get("/provider", response_model=ProviderOut)
def provider(request: Request) -> ProviderOut:
    """What is being watched and how it is set up."""
    settings = request.app.state.settings
    return ProviderOut(
        provider="folder",
        scan_seconds=settings.poll_interval,
        ignore=list(settings.ignore),
        max_files=settings.max_files,
        keep_days=settings.keep_days,
        children=[
            ChildStatusOut(
                id=s.id,
                name=s.name,
                folder=s.folder,
                exists=s.exists,
                baselined=s.baselined,
                truncated=s.truncated,
                files=s.files,
                scanned_at=_local(request, s.scanned_at),
            )
            for s in _service(request).statuses()
        ],
    )


@router.get("/files", response_model=list[FileEventOut])
def recent_files(
    request: Request,
    response: Response,
    child_id: Annotated[
        str | None, Query(description="Only this child's; omit for everyone's")
    ] = None,
    kind: Annotated[Kind | None, Query(description="Only new, updated or removed files")] = None,
    since: Annotated[
        datetime | None, Query(description="Only changes at or after this time")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    before: Annotated[
        datetime | None, Query(description="Only changes before this time (Admin's history)")
    ] = None,
    before_id: Annotated[
        int | None, Query(description="With `before`: the next page after this event")
    ] = None,
) -> list[FileEventOut]:
    """Files added, changed or removed recently, newest first."""
    if since is not None and since.tzinfo is not None:
        since = since.astimezone(UTC).replace(tzinfo=None)
    if before is not None and before.tzinfo is not None:
        before = before.astimezone(UTC).replace(tzinfo=None)
    events = _service(request).events(
        child_id=child_id, kind=kind, since=since, limit=limit, before=before, before_id=before_id
    )
    if before is not None and before_id is None:  # the first page of Admin's history: its real size
        response.headers["X-Total-Count"] = str(_service(request).count_events(before, child_id))
    return [_event_out(request, e) for e in events]


@router.delete("/files/history")
def delete_history(
    request: Request,
    before: Annotated[
        datetime, Query(description="Everything before this time (Admin sends today's midnight)")
    ],
    child: str | None = None,
) -> dict[str, int]:
    """Empties the list of past changes, one child's or everyone's. No file is touched (ADR-0067)."""
    if before.tzinfo is not None:
        before = before.astimezone(UTC).replace(tzinfo=None)
    return {"deleted": _service(request).delete_events(before=before, child_id=child)}


@router.delete("/files/{event_id}")
def delete_event(request: Request, event_id: int) -> dict[str, int]:
    """One past change off the list. No file is touched."""
    deleted = _service(request).delete_events(event_id=event_id)
    if not deleted:
        raise HTTPException(404, "Unknown change")
    return {"deleted": deleted}


@router.post("/scan", response_model=ScanOut)
def scan_now(request: Request) -> ScanOut:
    """Look at the folders now instead of waiting for the next poll."""
    if not request.app.state.settings.root.is_dir():
        raise HTTPException(503, "The storage folder is not mounted")
    report = _service(request).scan_once()
    return ScanOut(
        new=report.new, updated=report.updated, removed=report.removed, children=report.children
    )
