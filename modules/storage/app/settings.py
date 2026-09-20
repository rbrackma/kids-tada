"""Settings for the storage container, from environment variables.

Like the scan and classify modules, this takes no `.env` mount: compose passes it only the
STORAGE_* values it needs. It has no secrets to hold — the sign-in to OneDrive lives in the sync
engine's own container, and this one only ever *reads* a folder (ADR-0038).
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class SettingsError(ValueError):
    """An environment variable holds a value this module cannot use."""


# Names that are never worth reporting, matched against every path component, ignoring case.
# Office/LibreOffice lock and temp files, the half-downloaded suffixes browsers and sync clients
# use, hidden files (a sync engine keeps its bookkeeping in dot-files), and the folders a Synology
# creates by itself (thumbnails and the recycle bin) — none of which a parent put there.
DEFAULT_IGNORE = (
    "~$*",
    "*.tmp",
    "*.partial",
    "*.part",
    "*.crdownload",
    "*.swp",
    ".*",
    "Thumbs.db",
    "desktop.ini",
    "@eaDir",
    "#recycle",
    "@Recycle",
)


@dataclass(frozen=True)
class Settings:
    # The folder that holds one sub-folder per child (`<root>/<child name>`), mounted read-only.
    root: Path
    database_url: str
    # Where the children's ids and names come from (`GET /config`). Empty means none: nothing is
    # watched, because there is no child to attach a folder to.
    backend_url: str
    # Seconds between looks at the folders. 0 turns the background poller off, which is how the
    # tests drive it by hand.
    poll_interval: float
    children_cache_seconds: float
    timezone: str
    ignore: tuple[str, ...] = DEFAULT_IGNORE
    # A folder with more files than this is read only up to the cap and reported as truncated,
    # so pointing it at a photo library cannot make every scan expensive.
    max_files: int = 20000
    # How long a change stays in the list Admin shows.
    keep_days: int = 90

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env

        def text(name: str, default: str) -> str:
            return env.get(name, "").strip() or default

        def number(name: str, default: str, minimum: float) -> float:
            raw = text(name, default)
            try:
                value = float(raw)
            except ValueError:
                raise SettingsError(f"{name}={raw!r} is not a number") from None
            if value < minimum:
                raise SettingsError(f"{name}={raw} must be at least {minimum:g}")
            return value

        ignore_raw = env.get("STORAGE_IGNORE", "").strip()
        ignore = (
            tuple(part.strip() for part in ignore_raw.split(",") if part.strip())
            if ignore_raw
            else DEFAULT_IGNORE
        )

        return cls(
            root=Path(text("STORAGE_ROOT", "/storage")),
            database_url=text("STORAGE_DATABASE_URL", "sqlite:///./data/storage.db"),
            backend_url=text("STORAGE_BACKEND_URL", "").rstrip("/"),
            poll_interval=number("STORAGE_SCAN_SECONDS", "60", 0),
            children_cache_seconds=number("STORAGE_CHILDREN_CACHE_SECONDS", "300", 0),
            timezone=text("TIMEZONE", "Europe/Paris"),
            ignore=ignore,
            max_files=int(number("STORAGE_MAX_FILES", "20000", 1)),
            keep_days=int(number("STORAGE_KEEP_DAYS", "90", 1)),
        )
