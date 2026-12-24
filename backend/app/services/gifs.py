"""Daily celebration-GIF download from Giphy, and the parent review workflow.

Replaces the old one-time `scripts/download-gifs.py` (deleted) — GIFs are no
longer downloaded once and committed to git. Instead a daily APScheduler job
(see `app/main.py`) calls `run_daily_gif_download()`, which downloads a
number of new candidates per child, chosen in Admin, into
`data/gifs/pending/<child_id>/<giphy_id>.gif` and inserts a `GifCandidate`
row for each. A parent then reviews each candidate from the Admin app
(`app/api/gifs.py`), and `decide_gif()` moves the file to
`data/gifs/approved/<child_id>/<giphy_id>.gif` (kept — served to the kiosk)
or deletes it (discarded — but the DB row stays, so the same `giphy_id` is
never re-downloaded for that child).

`data/gifs/` sits next to `data/kids-tasks.db`, resolved relative to the
process's working directory exactly like `DATABASE_URL` (see
`app/db/session.py`) — so it lands inside the same `kids-tada-backend-data` volume,
without any compose.yml changes.

The Giphy key and each child's search words are set in Admin (ADR-0068), never in .env.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import UTC, datetime
from http.client import HTTPException
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.db.secret_store import ensure_key
from app.models import GifCandidate, GifDownloadSettings, GifSettings, GiphyConnection, GiphyPause
from app.services.child_settings import DEFAULT_GIPHY_KEYWORDS, effective_giphy_keywords
from app.services.pause import pause

logger = logging.getLogger("uvicorn.error")

GIPHY_SEARCH = "https://api.giphy.com/v1/gifs/search"
SEARCH_LIMIT = 25
# Safety cap on Giphy search calls per child per run — stops an exhausted or
# consistently-failing keyword from looping forever instead of just falling
# short of quota for the day.
MAX_SEARCH_ATTEMPTS_PER_KEYWORD = 20

# The hour (local to settings.timezone) the daily download job runs at —
# shared with app/main.py's CronTrigger so the Admin app can display the
# real schedule instead of a hardcoded, driftable copy of "03:00".
DAILY_DOWNLOAD_HOUR = 3

# A free Giphy key allows 100 calls an hour. Only searches are calls (each brings up to SEARCH_LIMIT
# GIFs), fetching a file is not. https://developers.giphy.com/docs/api
GIPHY_SEARCHES_AN_HOUR = 100

# New GIFs per child and per download, nightly or with the button, until a parent chooses in Admin.
# At most GIPHY_SEARCHES_AN_HOUR shared between the children: even at one search per GIF, a night
# stays within what Giphy allows.
DEFAULT_PER_DOWNLOAD = 15

# How many approved GIFs are kept at most, until a parent chooses another number in Admin
# (Famille → GIFs). Once reached, downloads pause; nothing is ever deleted because of it.
DEFAULT_MAX_KEPT = 300
_SETTINGS_ID = "global"

GIF_DATA_DIR = Path("data/gifs")
GIF_PENDING_ROOT = GIF_DATA_DIR / "pending"
GIF_APPROVED_ROOT = GIF_DATA_DIR / "approved"
GIF_PENDING_ROOT.mkdir(parents=True, exist_ok=True)
GIF_APPROVED_ROOT.mkdir(parents=True, exist_ok=True)


class GifNotFoundError(Exception):
    pass


class TooSoonError(Exception):
    """A second download for this child within a minute (ADR-0081): Giphy counts every search."""


class NoGiphyKeywordsError(Exception):
    """A parent removed every word for this child: there's nothing to search for."""


class GiphyNotConnectedError(Exception):
    """No Giphy key yet, or switched off for now."""


class GiphyKeyRefusedError(Exception):
    """Giphy doesn't accept this key: mistyped, or deleted since."""


class GiphySilentError(Exception):
    """Giphy gave nothing to work with: no answer, or GIFs that can't be fetched."""


class GifStorageError(Exception):
    """The GIFs came, and can't be written: the disk is full, or the folder isn't the backend's."""


def pending_path(child_id: str, giphy_id: str) -> Path:
    return GIF_PENDING_ROOT / child_id / f"{giphy_id}.gif"


def approved_path(child_id: str, giphy_id: str) -> Path:
    return GIF_APPROVED_ROOT / child_id / f"{giphy_id}.gif"


class GiphyLimitError(Exception):
    """Giphy's hourly number of searches is used up: nothing more to ask for now."""


_searches: deque[float] = deque()  # when each search of the last hour was made


def _count_search() -> None:
    now = time.monotonic()
    while _searches and now - _searches[0] >= 3600:
        _searches.popleft()
    if len(_searches) >= GIPHY_SEARCHES_AN_HOUR:
        raise GiphyLimitError
    _searches.append(now)


def search_giphy(api_key: str, term: str, offset: int = 0, limit: int = SEARCH_LIMIT) -> list[dict]:
    url = (
        f"{GIPHY_SEARCH}?api_key={urllib.parse.quote(api_key, safe='')}"
        f"&q={urllib.parse.quote(term)}&limit={limit}&offset={offset}&rating=g"
    )
    _count_search()
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return json.loads(resp.read())["data"]
    except urllib.error.HTTPError as e:
        if e.code == 429:  # the key is used elsewhere too, or before a restart
            raise GiphyLimitError from e
        if e.code in (401, 403):
            raise GiphyKeyRefusedError from e
        raise


def _set_refused(db: Session, refused: bool) -> None:
    row = db.get(GiphyConnection, _SETTINGS_ID)
    if row is not None and row.refused != refused:
        row.refused = refused
        db.commit()


def giphy_state(db: Session) -> str:
    """not_set | ok | paused | refused. All that Admin and the kiosk ever learn about the key."""
    row = db.get(GiphyConnection, _SETTINGS_ID)
    if row is None:
        return "not_set"
    # No readable key: the database was restored without its key file. A new one is needed all the same.
    if row.refused or row.api_key is None:
        return "refused"
    return "paused" if db.get(GiphyPause, _SETTINGS_ID) is not None else "ok"


def pause_giphy(db: Session, paused: bool) -> None:
    """Off without erasing the key, and on again."""
    if paused:
        db.merge(GiphyPause(id=_SETTINGS_ID, paused_at=datetime.now(UTC).replace(tzinfo=None)))
    else:
        db.query(GiphyPause).delete()
    db.commit()


def connect_giphy(db: Session, api_key: str) -> None:
    """Keeps the key once Giphy has answered a search made with it. Otherwise raises, and the key
    in place, if any, stays."""
    ensure_key()
    search_giphy(api_key, DEFAULT_GIPHY_KEYWORDS[0], limit=1)
    db.merge(GiphyConnection(id=_SETTINGS_ID, api_key=api_key, refused=False))
    db.query(GiphyPause).delete()
    db.commit()


def disconnect_giphy(db: Session) -> None:
    db.query(GiphyConnection).delete()
    db.query(GiphyPause).delete()
    db.commit()


def _giphy_key(db: Session) -> str:
    row = db.get(GiphyConnection, _SETTINGS_ID)
    if row is None or db.get(GiphyPause, _SETTINGS_ID) is not None:
        raise GiphyNotConnectedError
    if row.api_key is None:
        raise GiphyKeyRefusedError
    return row.api_key


def download_gif(url: str, dest: Path) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            content = resp.read()
    except (OSError, ValueError, HTTPException) as e:  # unreachable, a malformed address, cut short
        logger.warning("GIF download failed for %s: %s", dest.name, e)
        return False
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    except OSError as e:
        logger.error("The GIF %s can't be written: %s", dest, e)
        raise GifStorageError(str(e)) from e
    return True


# Giphy offers each GIF in several sizes, and doesn't promise any of them. The best fit first.
_SIZES = ("downsized", "downsized_medium", "fixed_height", "original")


def _gif_url(gif: dict) -> str | None:
    images = gif.get("images") or {}
    for size in _SIZES:
        if url := (images.get(size) or {}).get("url"):
            return url.split("?")[0]
    return None


def _download_for_child(db: Session, child: ChildConfig, keywords: list[str], quota: int) -> int:
    """Returns how many came. Raises GiphyLimitError or GiphySilentError only when not a single one
    did; GiphyKeyRefusedError and GifStorageError at once: nothing after them would work either."""
    if quota <= 0 or not keywords:
        return 0

    api_key = _giphy_key(db)
    seen_ids = {
        row.giphy_id for row in db.query(GifCandidate.giphy_id).filter_by(child_id=child.id)
    }
    downloaded = 0
    trouble = False  # a search or a GIF that failed, as opposed to nothing new to find
    offsets = dict.fromkeys(keywords, 0)
    keyword_index = 0

    # No child uses up the searches of the others.
    searches = min(MAX_SEARCH_ATTEMPTS_PER_KEYWORD * len(keywords), max_per_download(db))
    for _attempt in range(searches):
        if downloaded >= quota:
            break
        keyword = keywords[keyword_index % len(keywords)]
        keyword_index += 1

        try:
            results = search_giphy(api_key, keyword, offset=offsets[keyword])
        except GiphyLimitError:
            logger.warning("Giphy allows no more searches this hour (child %s: %d/%d)", child.id, downloaded, quota)
            if downloaded == 0:
                raise
            break
        except GiphyKeyRefusedError:
            logger.warning("Giphy refuses the key: paste a new one in Admin (Famille, GIFs)")
            _set_refused(db, True)
            raise
        except Exception as e:  # noqa: BLE001 - one keyword's failure (network, quota, bad JSON) must never stop the others
            logger.warning("Giphy search failed for %r (child %s): %s", keyword, child.id, e)
            trouble = True
            continue
        _set_refused(db, False)
        offsets[keyword] += SEARCH_LIMIT

        for gif in results:
            if downloaded >= quota:
                break
            giphy_id = gif.get("id")
            if giphy_id in seen_ids:
                continue
            seen_ids.add(giphy_id)

            # One GIF Giphy describes badly must not cost the parent all the others.
            url = _gif_url(gif)
            if not giphy_id or not url:
                logger.warning("Giphy sent a GIF without an address (%s): skipped", giphy_id)
                trouble = True
                continue
            if not download_gif(url, pending_path(child.id, giphy_id)):
                trouble = True
                continue

            db.add(GifCandidate(
                giphy_id=giphy_id,
                child_id=child.id,
                keyword=keyword,
                title=gif.get("title") or "",
            ))
            db.commit()
            downloaded += 1

    if downloaded == 0 and trouble:
        raise GiphySilentError
    return downloaded


def get_max_kept(db: Session) -> int:
    row = db.get(GifSettings, _SETTINGS_ID)
    return DEFAULT_MAX_KEPT if row is None else row.max_kept


def set_max_kept(db: Session, max_kept: int) -> None:
    db.merge(GifSettings(id=_SETTINGS_ID, max_kept=max_kept))
    db.commit()


def children_with_keywords(db: Session) -> int:
    return sum(1 for c in settings.children if effective_giphy_keywords(db, c))


def max_per_download(db: Session) -> int:
    """100 with one child, 50 each with two, 33 with three."""
    return max(1, GIPHY_SEARCHES_AN_HOUR // max(1, children_with_keywords(db)))


def get_per_download(db: Session) -> int:
    """Never above what is possible now: another child may have joined since a parent chose."""
    row = db.get(GifDownloadSettings, _SETTINGS_ID)
    return min(DEFAULT_PER_DOWNLOAD if row is None else row.per_child, max_per_download(db))


def set_per_download(db: Session, per_child: int) -> None:
    db.merge(GifDownloadSettings(id=_SETTINGS_ID, per_child=per_child))
    db.commit()


def run_daily_gif_download(db: Session) -> dict[str, int]:
    """Entry point called by the scheduler (see app/main.py). Returns how many
    new candidates were downloaded per child — empty dict if nothing ran."""
    if giphy_state(db) in ("not_set", "paused"):
        logger.info("Giphy is not connected or is switched off (Admin, Famille, GIFs) — skipping daily GIF download")
        return {}

    keywords_by_child = {c.id: effective_giphy_keywords(db, c) for c in settings.children}
    children = [c for c in settings.children if keywords_by_child[c.id]]
    if not children:
        logger.info("No child has any Giphy keyword — skipping daily GIF download")
        return {}

    approved_count = db.query(GifCandidate).filter_by(status="approved").count()
    max_kept = get_max_kept(db)
    if approved_count >= max_kept:
        logger.info(
            "Limit of kept GIFs reached (%d/%d approved) — skipping daily GIF download until a "
            "parent removes some or raises the limit in Admin's 'kept GIFs' section",
            approved_count, max_kept,
        )
        return {}

    quota = get_per_download(db)
    results = {}
    for child in children:
        try:
            results[child.id] = _download_for_child(db, child, keywords_by_child[child.id], quota)
        except (GiphyLimitError, GiphySilentError):
            results[child.id] = 0
        except (GiphyKeyRefusedError, GifStorageError):
            break
    return results


def run_manual_gif_download_for_child(db: Session, child: ChildConfig) -> int:
    """Admin-triggered immediate download for one child (see the "Télécharger
    maintenant" button in the Admin app) — lets a parent test the pipeline
    right away instead of waiting for the next `run_daily_gif_download` run
    at `DAILY_DOWNLOAD_HOUR`. Still respects the limit of kept GIFs so a test
    run can't push past the configured cap; returns 0 rather than raising
    when that cap is already reached, since it's not an error the parent
    needs to fix (freeing room via the "kept GIFs" section is the fix)."""
    if giphy_state(db) == "not_set":
        raise GiphyNotConnectedError

    keywords = effective_giphy_keywords(db, child)
    if not keywords:
        raise NoGiphyKeywordsError(child.id)

    approved_count = db.query(GifCandidate).filter_by(status="approved").count()
    if approved_count >= get_max_kept(db):
        return 0

    _giphy_key(db)  # no key that works: nothing was asked of Giphy, so the next try isn't too soon
    if not pause.allow(("gifs", child.id), 1):
        raise TooSoonError(child.id)
    return _download_for_child(db, child, keywords, get_per_download(db))


def decide_gif(db: Session, candidate_id: int, decision: str) -> GifCandidate:
    """Applies a parent's keep/discard decision — used both for the initial
    review (from `pending`) and for re-reviewing an already-`approved` GIF to
    free disk space (see `get_max_kept`). Never deletes the DB row, so a
    discarded `giphy_id` is never re-downloaded for that child."""
    row = db.get(GifCandidate, candidate_id)
    if row is None or row.status not in ("pending", "approved"):
        raise GifNotFoundError(candidate_id)

    if decision == "keep":
        if row.status == "pending":
            src = pending_path(row.child_id, row.giphy_id)
            dest = approved_path(row.child_id, row.giphy_id)
            dest.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dest)
            row.status = "approved"
        # already approved: no-op, nothing to move
    else:
        src = (
            pending_path(row.child_id, row.giphy_id)
            if row.status == "pending"
            else approved_path(row.child_id, row.giphy_id)
        )
        src.unlink(missing_ok=True)
        row.status = "discarded"

    row.decided_at = datetime.now(UTC)
    db.commit()
    return row


def decide_pending_gifs(db: Session, ids: list[int], decision: str) -> int:
    """The same answer for many waiting GIFs at once. Returns how many got it. One decided
    meanwhile is left as it is, and one whose file is gone is discarded: nothing to keep."""
    wanted = set(ids)
    done = 0
    for row in db.query(GifCandidate).filter_by(status="pending").all():
        if row.id not in wanted:
            continue
        missing = not pending_path(row.child_id, row.giphy_id).exists()
        decide_gif(db, row.id, "discard" if missing else decision)
        done += 1
    return done
