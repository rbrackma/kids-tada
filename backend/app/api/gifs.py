import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.db.secret_store import SecretStorageError
from app.db.session import get_db
from app.models import GifCandidate
from app.schemas import (
    ApprovedGifOut,
    DecideGifRequest,
    DecideGifsRequest,
    GifCandidateOut,
    GifDownloadResultOut,
    GifStatsOut,
    GiphyKeyRequest,
    GiphyKeywordsOut,
    GiphyPausedIn,
    UpdateGifSettingsRequest,
    UpdateGiphyKeywordsRequest,
)
from app.services.child_settings import (
    clear_giphy_keywords_override,
    effective_giphy_keywords,
    get_giphy_keywords_override,
    set_giphy_keywords_override,
)
from app.services.gifs import (
    DAILY_DOWNLOAD_HOUR,
    GifNotFoundError,
    GifStorageError,
    GiphyKeyRefusedError,
    GiphyLimitError,
    GiphyNotConnectedError,
    GiphySilentError,
    NoGiphyKeywordsError,
    TooSoonError,
    children_with_keywords,
    connect_giphy,
    decide_gif,
    decide_pending_gifs,
    disconnect_giphy,
    get_max_kept,
    get_per_download,
    giphy_state,
    max_per_download,
    pause_giphy,
    pending_path,
    run_manual_gif_download_for_child,
    set_max_kept,
    set_per_download,
)
from app.services.pause import pause

logger = logging.getLogger("uvicorn.error")

router = APIRouter(tags=["gifs"])


def _child_config_or_404(child_id: str) -> ChildConfig:
    for child in settings.children:
        if child.id == child_id:
            return child
    raise HTTPException(status_code=404, detail="Unknown child")


def _giphy_keywords_out(db: Session, child: ChildConfig) -> GiphyKeywordsOut:
    return GiphyKeywordsOut(
        child_id=child.id,
        keywords=effective_giphy_keywords(db, child),
        is_override=get_giphy_keywords_override(db, child.id) is not None,
    )


@router.get("/gifs/pending", response_model=list[GifCandidateOut])
def list_pending(db: Session = Depends(get_db)) -> list[GifCandidateOut]:  # noqa: B008 - FastAPI DI idiom
    rows = db.query(GifCandidate).filter_by(status="pending").order_by(GifCandidate.downloaded_at).all()
    return [
        GifCandidateOut(
            id=r.id, child_id=r.child_id, title=r.title, keyword=r.keyword,
            downloaded_at=r.downloaded_at.isoformat(),
        )
        for r in rows
    ]


@router.get("/gifs/pending/{candidate_id}/file")
def get_pending_file(candidate_id: int, db: Session = Depends(get_db)):  # noqa: B008 - FastAPI DI idiom
    row = db.get(GifCandidate, candidate_id)
    if row is None or row.status != "pending":
        raise HTTPException(status_code=404, detail="Unknown pending GIF")
    path = pending_path(row.child_id, row.giphy_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="GIF file missing on disk")
    return FileResponse(path, media_type="image/gif")


@router.get("/gifs/approved", response_model=list[ApprovedGifOut])
def list_approved(db: Session = Depends(get_db)) -> list[ApprovedGifOut]:  # noqa: B008 - FastAPI DI idiom
    rows = db.query(GifCandidate).filter_by(status="approved").order_by(GifCandidate.decided_at).all()
    return [
        ApprovedGifOut(
            id=r.id, child_id=r.child_id, title=r.title, keyword=r.keyword,
            url=f"/gif-files/{r.child_id}/{r.giphy_id}.gif",
        )
        for r in rows
    ]


@router.get("/gifs/stats", response_model=GifStatsOut)
def gif_stats(db: Session = Depends(get_db)) -> GifStatsOut:  # noqa: B008 - FastAPI DI idiom
    pending_count = db.query(GifCandidate).filter_by(status="pending").count()
    approved_count = db.query(GifCandidate).filter_by(status="approved").count()
    return GifStatsOut(
        pending_count=pending_count, approved_count=approved_count,
        giphy_max_kept_on_disk=get_max_kept(db),
        daily_download_hour=DAILY_DOWNLOAD_HOUR, timezone=settings.timezone,
        per_download=get_per_download(db), per_download_max=max_per_download(db),
        children_with_keywords=children_with_keywords(db), giphy=giphy_state(db),
    )


@router.put("/gifs/settings", response_model=GifStatsOut)
def update_gif_settings(
    body: UpdateGifSettingsRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> GifStatsOut:
    """Below what is already kept, nothing is deleted: downloads pause (ADR-0067)."""
    if body.per_download is not None and body.per_download > max_per_download(db):
        raise HTTPException(status_code=422, detail=f"At most {max_per_download(db)} GIFs per child")
    if body.max_kept is not None:
        set_max_kept(db, body.max_kept)
    if body.per_download is not None:
        set_per_download(db, body.per_download)
    return gif_stats(db)


@router.put("/gifs/giphy-key", response_model=GifStatsOut)
def set_giphy_key(body: GiphyKeyRequest, db: Session = Depends(get_db)) -> GifStatsOut:  # noqa: B008 - FastAPI DI idiom
    """Checked with Giphy before it is kept (ADR-0068). It can be replaced or removed, never read back."""
    if not pause.allow("giphy-key", 5):
        raise HTTPException(status_code=425, detail="Too many keys tried in a minute")
    try:
        connect_giphy(db, body.api_key.strip())
    except GiphyKeyRefusedError:
        raise HTTPException(status_code=422, detail="Giphy does not accept this key")
    except GiphyLimitError:
        raise HTTPException(status_code=429, detail="Giphy allows no more searches this hour")
    except (OSError, ValueError, KeyError):
        raise HTTPException(status_code=502, detail="Giphy does not answer")
    except SecretStorageError as exc:
        logger.error("%s: the Giphy key was not kept", exc)
        raise HTTPException(status_code=500, detail=str(exc))
    return gif_stats(db)


@router.delete("/gifs/giphy-key", response_model=GifStatsOut)
def remove_giphy_key(db: Session = Depends(get_db)) -> GifStatsOut:  # noqa: B008 - FastAPI DI idiom
    """GIFs already downloaded stay."""
    disconnect_giphy(db)
    return gif_stats(db)


@router.put("/gifs/giphy-paused", response_model=GifStatsOut)
def set_giphy_paused(body: GiphyPausedIn, db: Session = Depends(get_db)) -> GifStatsOut:  # noqa: B008 - FastAPI DI idiom
    """Off for now, or on again. The key stays on the NAS either way."""
    pause_giphy(db, body.paused)
    return gif_stats(db)


@router.get("/kiosk/giphy/status")
def kiosk_giphy_status(db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """{state: not_set | ok | paused | refused} -- for the kiosk's ⚙️. The key itself is pasted in Admin."""
    return {"state": giphy_state(db)}


@router.post("/gifs/pending/decide", response_model=GifStatsOut)
def decide_pending(body: DecideGifsRequest, db: Session = Depends(get_db)) -> GifStatsOut:  # noqa: B008 - FastAPI DI idiom
    """« Keep all » and « Delete all » in Admin."""
    try:
        decide_pending_gifs(db, body.ids, body.decision)
    except OSError as exc:
        raise HTTPException(status_code=507, detail=f"The GIFs can't be moved on the disk: {exc}")
    return gif_stats(db)


@router.post("/gifs/{candidate_id}/decide", response_model=GifCandidateOut)
def decide(
    candidate_id: int, body: DecideGifRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> GifCandidateOut:
    try:
        row = decide_gif(db, candidate_id, body.decision)
    except GifNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown or already-discarded GIF")
    return GifCandidateOut(
        id=row.id, child_id=row.child_id, title=row.title, keyword=row.keyword,
        downloaded_at=row.downloaded_at.isoformat(),
    )


@router.get("/children/{child_id}/gifs", response_model=list[ApprovedGifOut])
def list_child_gifs(child_id: str, db: Session = Depends(get_db)) -> list[ApprovedGifOut]:  # noqa: B008 - FastAPI DI idiom
    rows = db.query(GifCandidate).filter_by(status="approved", child_id=child_id).all()
    return [
        ApprovedGifOut(
            id=r.id, child_id=r.child_id, title=r.title, keyword=r.keyword,
            url=f"/gif-files/{r.child_id}/{r.giphy_id}.gif",
        )
        for r in rows
    ]


@router.post("/children/{child_id}/gifs/download", response_model=GifDownloadResultOut)
def trigger_gif_download(child_id: str, db: Session = Depends(get_db)) -> GifDownloadResultOut:  # noqa: B008 - FastAPI DI idiom
    child = _child_config_or_404(child_id)
    try:
        downloaded = run_manual_gif_download_for_child(db, child)
    except TooSoonError:
        raise HTTPException(status_code=425, detail="Asked less than a minute ago")
    except NoGiphyKeywordsError:
        raise HTTPException(status_code=400, detail="This child has no Giphy keywords configured")
    except GiphyLimitError:
        raise HTTPException(status_code=429, detail="Giphy allows no more searches this hour")
    except (GiphyNotConnectedError, GiphyKeyRefusedError):
        raise HTTPException(status_code=409, detail="Connect Giphy first")
    except GiphySilentError:
        raise HTTPException(status_code=502, detail="Giphy does not answer, or sends no GIF that can be fetched")
    except GifStorageError as exc:
        raise HTTPException(status_code=507, detail=f"The GIFs can't be written to the disk: {exc}")
    return GifDownloadResultOut(child_id=child.id, downloaded=downloaded)


@router.get("/children/{child_id}/giphy-keywords", response_model=GiphyKeywordsOut)
def get_child_giphy_keywords(child_id: str, db: Session = Depends(get_db)) -> GiphyKeywordsOut:  # noqa: B008 - FastAPI DI idiom
    child = _child_config_or_404(child_id)
    return _giphy_keywords_out(db, child)


@router.put("/children/{child_id}/giphy-keywords", response_model=GiphyKeywordsOut)
def update_child_giphy_keywords(
    child_id: str, body: UpdateGiphyKeywordsRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> GiphyKeywordsOut:
    child = _child_config_or_404(child_id)
    set_giphy_keywords_override(db, child.id, body.keywords)
    return _giphy_keywords_out(db, child)


@router.delete("/children/{child_id}/giphy-keywords", response_model=GiphyKeywordsOut)
def reset_child_giphy_keywords(child_id: str, db: Session = Depends(get_db)) -> GiphyKeywordsOut:  # noqa: B008 - FastAPI DI idiom
    child = _child_config_or_404(child_id)
    clear_giphy_keywords_override(db, child.id)
    return _giphy_keywords_out(db, child)
