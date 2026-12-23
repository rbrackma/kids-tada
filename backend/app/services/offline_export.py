"""Builds a self-contained, offline kiosk page for a holiday with no internet (ADR-0045).

This is a different problem from ADR-0021's kiosk offline resilience: that is a browser tab
surviving a brief LAN blip while the backend stays reachable. This is the household itself
being somewhere with no internet for weeks, on different hardware, with no NAS in reach.

The output is one HTML file (backend/app/templates/offline_kiosk.html, with every task and a
batch of celebration GIFs embedded as JSON — no Docker, no server, no credentials, and after
it is generated, no further contact with this backend at all. Opening it in any browser is the
whole deployment story; ticking a task there writes only to that page's own localStorage
(app/templates/offline_kiosk.html has the client side of this).

What is deliberately NOT exported: Google Tasks credentials or tokens (the page has no way to
reach Google, or anything else, at all), coin balances (a household reconciles the holiday's
total by hand with the coin-adjustment tool once they are back — ADR-0045's own "why" section),
and the reward catalogue (nothing here can be redeemed offline).
"""
from __future__ import annotations

import base64
import json
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.models import GifCandidate
from app.services.gifs import approved_path
from app.services.reward_unit import get_reward_unit
from app.services.task_provider import get_task_provider
from app.utils import extract_time_hint, split_evenly

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "offline_kiosk.html"
DATA_MARKER = "/*__KIDS_TADA_OFFLINE_DATA__*/"

EXPORT_DIR = Path("data/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

# Hard ceilings, not just good-sense defaults — an Admin page with no auth (ADR-0002-style)
# must not be able to be pointed at a number large enough to hang the request or fill the disk.
MAX_DAYS = 60
MAX_GIFS = 300


class NoChildrenConfiguredError(Exception):
    """Nothing to export — no CHILD_N_* is set up."""


class ProviderUnavailableError(Exception):
    """The task provider (Google Tasks today) failed while materialising the window.

    Reading N days for every child is many more provider calls than a single kiosk poll
    ever makes, so a transient failure is more likely to be hit here than anywhere else
    that calls the provider — and unlike a kiosk poll (ADR-0021 already covers that with a
    cache and a stale badge), a parent sitting in front of Admin generating a holiday pack
    deserves a clear "try again", not a raw 500.
    """

    def __init__(self, child_id: str) -> None:
        super().__init__(child_id)
        self.child_id = child_id


class InvalidExportRequestError(Exception):
    """`days` or `gif_count` is out of the sane range this endpoint accepts."""


def _today_local() -> date:
    """Same convention as services/tasks.py's own _today_local() — the household's
    configured timezone, not the process's. Kept as its own copy rather than a
    cross-module import of a private helper; see services/tasks.py for the original."""
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo(settings.timezone)).date()


def _start_time(title: str) -> str | None:
    """"HH:MM" parsed from a task's own title (ADR-0009), or None. Deliberately just the
    time of day, not a full ISO datetime: the offline page has no "today" of its own at
    generation time — that is decided later, on whatever real day the export is opened —
    so there is no date to build a datetime against, and none is needed to show a badge
    or sort within a section.
    """
    hint = extract_time_hint(title)
    if hint is None:
        return None
    hour, minute = hint
    return f"{hour:02d}:{minute:02d}"


def _tasks_by_date(child: ChildConfig, start: date, days: int) -> dict[str, list[dict]]:
    """One child's tasks for each day of the window, via the *live* task provider
    (Google today — the same seam ADR-0044 built). Reusing it here means the DAYCODE
    weekday matching (ADR-0019) is resolved exactly once, at export time, by the code
    that already owns it — the offline page never has to re-implement it.
    """
    provider = get_task_provider(child)
    by_date: dict[str, list[dict]] = {}
    for offset in range(days):
        day = start + timedelta(days=offset)
        try:
            tasks = provider.list_tasks(child, day)
        except Exception as exc:
            raise ProviderUnavailableError(child.id) from exc
        by_date[day.isoformat()] = [
            {
                "id": task.id,
                "title": task.title,
                "section_label": task.section_label,
                "section_id": task.section_id,
                "start_time": _start_time(task.title),
            }
            for task in tasks
        ]
    return by_date


def _approved_gifs(db: Session, child_id: str, limit: int) -> list[GifCandidate]:
    """This child's most recently approved GIFs, most recent first — capped at what
    actually exists; asking for more than a child has just gives all of them.
    """
    if limit <= 0:
        return []
    return (
        db.query(GifCandidate)
        .filter(GifCandidate.child_id == child_id, GifCandidate.status == "approved")
        .order_by(GifCandidate.decided_at.desc(), GifCandidate.id.desc())
        .limit(limit)
        .all()
    )


def _gif_data_uri(row: GifCandidate) -> str | None:
    """Base64-embedded so the page never has to load a file relative to itself —
    some browsers refuse even same-folder relative loads for a page opened via
    file://, and this file may not even stay next to a folder of GIFs once it is
    forwarded on (e.g. as a single email attachment).
    """
    try:
        raw = approved_path(row.child_id, row.giphy_id).read_bytes()
    except OSError:
        return None
    return "data:image/gif;base64," + base64.b64encode(raw).decode("ascii")


@dataclass(frozen=True)
class SizeEstimate:
    gifs_available: int
    avg_gif_bytes: int
    gif_bytes_total: int
    shell_bytes: int
    total_bytes: int


def estimate_export_size(db: Session, gif_count: int, child_ids: list[str] | None = None) -> SizeEstimate:
    """A fast, local-files-only estimate — no Google Tasks calls, so a parent can drag a
    slider and see the number move without waiting on the network. Task data barely
    moves the total (a season of chores is a few KB of text even for two children and
    two months); the GIFs, base64-embedded, are what actually decides the size.

    `child_ids`, when given, scopes `gifs_available` to only those children's own approved
    GIFs — otherwise a household where one child has far more approved GIFs than another
    would see a misleadingly high number while only the other child is selected.
    """
    query = db.query(GifCandidate).filter(GifCandidate.status == "approved")
    if child_ids is not None:
        query = query.filter(GifCandidate.child_id.in_(child_ids))
    sizes = []
    for row in query.all():
        try:
            sizes.append(approved_path(row.child_id, row.giphy_id).stat().st_size)
        except OSError:
            continue
    avg = int(sum(sizes) / len(sizes)) if sizes else 0
    chosen = max(0, min(gif_count, len(sizes)))
    gif_bytes_total = (avg * chosen * 4) // 3  # base64 inflates raw bytes by ~4/3
    shell_bytes = TEMPLATE_PATH.stat().st_size if TEMPLATE_PATH.exists() else 12_000
    return SizeEstimate(
        gifs_available=len(sizes), avg_gif_bytes=avg, gif_bytes_total=gif_bytes_total,
        shell_bytes=shell_bytes, total_bytes=gif_bytes_total + shell_bytes,
    )


@dataclass(frozen=True)
class ExportResult:
    filename: str
    path: Path
    size_bytes: int
    created_at: datetime
    days: int
    gif_count: int
    child_ids: list[str]


def build_offline_export(
    db: Session, days: int, gif_count: int, child_ids: list[str] | None = None
) -> ExportResult:
    """Generates the zip and writes it to EXPORT_DIR.

    `child_ids`, when given, exports only those children — one, two, or any subset — still in
    their *configured* order (never the order they were listed in the request), so the output
    never depends on how a caller happened to send them. `None` (the default) exports every
    configured child, same as before this parameter existed.

    Raises InvalidExportRequestError for an out-of-range `days`/`gif_count`, an empty
    `child_ids`, or a `child_ids` entry that names no real child; NoChildrenConfiguredError if
    there is nothing to export at all (none of these are the caller's to turn into an HTTP
    4xx); or ProviderUnavailableError if the task provider fails partway through (a 503 —
    nothing on disk is written in that case).
    """
    if not (1 <= days <= MAX_DAYS):
        raise InvalidExportRequestError(f"days must be between 1 and {MAX_DAYS}")
    if not (0 <= gif_count <= MAX_GIFS):
        raise InvalidExportRequestError(f"gif_count must be between 0 and {MAX_GIFS}")
    all_children = settings.children
    if not all_children:
        raise NoChildrenConfiguredError

    if child_ids is None:
        children = all_children
    else:
        if not child_ids:
            raise InvalidExportRequestError("child_ids must not be empty")
        unknown = sorted(set(child_ids) - {c.id for c in all_children})
        if unknown:
            raise InvalidExportRequestError(f"unknown child id(s): {', '.join(unknown)}")
        wanted = set(child_ids)
        children = [c for c in all_children if c.id in wanted]

    start = _today_local()
    end = start + timedelta(days=days - 1)
    quotas = split_evenly(gif_count, len(children))

    payload_children = []
    for child, quota in zip(children, quotas, strict=True):
        gifs = [g for g in (_gif_data_uri(row) for row in _approved_gifs(db, child.id, quota)) if g]
        payload_children.append({
            "id": child.id,
            "name": child.name,
            "color": child.color,
            "tasks_by_date": _tasks_by_date(child, start, days),
            "gifs": gifs,
        })

    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "window": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "coin_value": settings.default_coin_value,
        "reward_unit": get_reward_unit(db),
        "children": payload_children,
    }

    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    if DATA_MARKER not in template:
        raise RuntimeError(f"offline_kiosk.html is missing its {DATA_MARKER} marker")
    html = template.replace(DATA_MARKER, json.dumps(payload, ensure_ascii=False))

    created_at = datetime.now(UTC)
    stamp = created_at.strftime("%Y%m%d-%H%M%S")
    filename = f"kids-tada-offline-{stamp}.zip"
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)  # same as-needed pattern as services/gifs.py
    path = EXPORT_DIR / filename

    readme = (
        "Kids Tada — pack hors ligne\n"
        "============================\n\n"
        f"Généré le {created_at.strftime('%d/%m/%Y à %H:%M')} pour la période du "
        f"{start.strftime('%d/%m/%Y')} au {end.strftime('%d/%m/%Y')}.\n\n"
        "Comment l'utiliser :\n"
        "1. Décompresse ce fichier zip n'importe où (une clé USB, le bureau, peu importe).\n"
        "2. Ouvre kids-tada-offline.html avec un navigateur (double-clic dessus suffit).\n"
        "   Aucune connexion, aucune installation : la page fonctionne seule.\n"
        "3. Chaque enfant peut cocher ses tâches du jour ; la page garde tout en mémoire\n"
        "   même si tu la fermes et la rouvres.\n"
        "4. De retour à la maison, note le nombre de pièces affiché pour chaque enfant\n"
        "   et ajoute-le dans Admin -> Pièces -> Ajustement direct.\n\n"
        "Cette page ne contient aucun mot de passe ni identifiant, et ne se connecte à\n"
        "rien : elle ne peut ni voir ni modifier quoi que ce soit sur le NAS.\n"
    )

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("kids-tada-offline.html", html)
        zf.writestr("LISEZ-MOI.txt", readme)

    return ExportResult(
        filename=filename, path=path, size_bytes=path.stat().st_size, created_at=created_at,
        days=days, gif_count=sum(len(c["gifs"]) for c in payload_children),
        child_ids=[c.id for c in children],
    )


def list_exports() -> list[ExportResult]:
    """Every export still sitting in EXPORT_DIR, newest first — these accumulate (nothing
    ages them out automatically), so the Admin page also needs to be able to remove one.
    """
    results = []
    for path in sorted(EXPORT_DIR.glob("kids-tada-offline-*.zip"), reverse=True):
        stat = path.stat()
        results.append(ExportResult(
            filename=path.name, path=path, size_bytes=stat.st_size,
            created_at=datetime.fromtimestamp(stat.st_mtime, UTC),
            days=0, gif_count=0, child_ids=[],
        ))
    return results


def list_older_exports() -> list[ExportResult]:
    """Every pack but the newest one: Admin's folded history."""
    return list_exports()[1:]


def delete_older_exports() -> int:
    """The files themselves go; the newest pack stays."""
    older = list_older_exports()
    for export in older:
        export.path.unlink(missing_ok=True)
    return len(older)


class ExportNotFoundError(Exception):
    pass


def delete_export(filename: str) -> None:
    path = _safe_export_path(filename)
    try:
        path.unlink()
    except FileNotFoundError:
        raise ExportNotFoundError(filename) from None


def export_file_path(filename: str) -> Path:
    """The on-disk path of an existing export, for streaming to a browser — same traversal
    and naming guards as deletion, plus it must actually exist.
    """
    path = _safe_export_path(filename)
    if not path.is_file():
        raise ExportNotFoundError(filename)
    return path


def _safe_export_path(filename: str) -> Path:
    """Resolves `filename` to a real file inside EXPORT_DIR, or raises — never follows a
    path outside it. `filename` comes straight off the URL, so a value like
    `../../.env` must be refused, not resolved.
    """
    candidate = (EXPORT_DIR / filename).resolve()
    if candidate.parent != EXPORT_DIR.resolve() or not candidate.name.startswith("kids-tada-offline-"):
        raise ExportNotFoundError(filename)
    return candidate
