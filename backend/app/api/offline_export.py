"""Offline kiosk export, for the Admin app (ADR-0045).

Generates and manages the self-contained offline-kiosk zip on the NAS's own disk, and serves
it back for download from the Admin UI. No auth model here either (ADR-0002-style): the worst
an unexpected caller can do is generate, download or delete a zip of already-local,
non-secret task titles and GIFs — never touch a credential, since none are ever read
(app/services/offline_export.py never imports anything Google-shaped).
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.error_codes import coded
from app.db.session import get_db
from app.services.history import TOTAL_HEADER
from app.services.offline_export import (
    ExportNotFoundError,
    InvalidExportRequestError,
    NoChildrenConfiguredError,
    ProviderUnavailableError,
    build_offline_export,
    delete_export,
    delete_older_exports,
    estimate_export_size,
    export_file_path,
    list_exports,
    list_older_exports,
)

router = APIRouter(prefix="/admin/offline-export", tags=["offline-export"])


class SizeEstimateOut(BaseModel):
    gifs_available: int
    avg_gif_bytes: int
    gif_bytes_total: int
    shell_bytes: int
    total_bytes: int


class ExportOut(BaseModel):
    filename: str
    size_bytes: int
    created_at: str
    days: int
    gif_count: int
    child_ids: list[str]


class ExportIn(BaseModel):
    days: int
    gif_count: int
    # One, two, or any subset of the configured children — omitted or null exports everyone,
    # same as before this field existed.
    child_ids: list[str] | None = None


@router.get("/estimate", response_model=SizeEstimateOut)
def estimate(
    gif_count: int = 0, child_ids: list[str] | None = Query(None),  # noqa: B008 - FastAPI DI idiom
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> SizeEstimateOut:
    result = estimate_export_size(db, gif_count, child_ids)
    return SizeEstimateOut(**result.__dict__)


@router.get("", response_model=list[ExportOut])
def list_offline_exports(
    response: Response,
    scope: Literal["current", "history"] | None = None,
    limit: int | None = Query(default=None, ge=1, le=500),
    before: str | None = None,
) -> list[ExportOut]:
    """Newest first. `scope=current`: the newest one; `scope=history`: the others, paged with
    `limit` and `before`, the last file name shown (ADR-0053). No parameters: every one."""
    if scope == "history":
        found = list_older_exports()
        response.headers[TOTAL_HEADER] = str(len(found))
    else:
        found = list_exports()[:1] if scope == "current" else list_exports()
    if before is not None:
        found = [r for r in found if r.filename < before]
    return [
        ExportOut(
            filename=r.filename, size_bytes=r.size_bytes, created_at=r.created_at.isoformat(),
            days=r.days, gif_count=r.gif_count, child_ids=r.child_ids,
        )
        for r in found[:limit]
    ]


@router.post("", response_model=ExportOut)
def create_offline_export(
    body: ExportIn, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> ExportOut:
    try:
        result = build_offline_export(db, body.days, body.gif_count, body.child_ids)
    except NoChildrenConfiguredError:
        raise HTTPException(status_code=409, detail="No children are configured", headers=coded("no_children")) from None
    except InvalidExportRequestError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except ProviderUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not read tasks for child '{exc.child_id}' — the task provider is unavailable",
            headers=coded("lists_unreadable"),
        ) from None
    return ExportOut(
        filename=result.filename, size_bytes=result.size_bytes,
        created_at=result.created_at.isoformat(), days=result.days,
        gif_count=result.gif_count, child_ids=result.child_ids,
    )


@router.get("/{filename}/download")
def download_offline_export(filename: str) -> FileResponse:
    try:
        path = export_file_path(filename)
    except ExportNotFoundError:
        raise HTTPException(status_code=404, detail="No such export") from None
    return FileResponse(path, media_type="application/zip", filename=path.name)


@router.delete("/history")
def remove_older_exports() -> dict[str, int]:
    """Every pack but the newest one, off the NAS."""
    return {"deleted": delete_older_exports()}


@router.delete("/{filename}")
def remove_offline_export(filename: str) -> dict:
    try:
        delete_export(filename)
    except ExportNotFoundError:
        raise HTTPException(status_code=404, detail="No such export") from None
    return {"deleted": filename}
