"""Settings for the classify container, from environment variables.

Like the scan module, this takes no `.env` mount: compose passes it only the CLASSIFY_*
values it needs, so a container with write access to the scans folder never holds the
household's Google or Pronote secrets.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class SettingsError(ValueError):
    """An environment variable holds a value this module cannot use."""


@dataclass(frozen=True)
class Settings:
    scan_dir: Path
    database_url: str
    # Where the children's ids and names come from (`GET /config`). Empty means none:
    # documents are then still classified by subject, just never assigned to a child.
    backend_url: str
    # Seconds between looks at the folder. 0 turns the background poller off, which is
    # how the tests drive it by hand.
    poll_interval: float
    # A file younger than this is ignored: someone may still be copying it in.
    min_file_age: float
    children_cache_seconds: float
    timezone: str
    # Owner of the child/subject folders this module creates. Unset means root, which can
    # stop your own DSM account from renaming or deleting what is inside them.
    output_uid: int | None
    output_gid: int | None
    # File into the folders that already exist for a child (their school-year course folders)
    # instead of the built-in subject names — ADR-0039. Off by default: off, behaviour is
    # exactly as before.
    course_folders: bool = False
    # Folders that are never offered as a place to file (compared ignoring case and accents).
    course_ignore: tuple[str, ...] = ("templates",)
    # How many days a deleted scan stays in the trash before it is erased for good (ADR-0040).
    # 0 keeps it forever: nothing is ever erased.
    trash_days: int = 30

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

        def owner(name: str) -> int | None:
            raw = env.get(name, "").strip()
            if not raw:
                return None
            try:
                value = int(raw)
            except ValueError:
                raise SettingsError(f"{name}={raw!r} is not a number") from None
            if value < 0:
                raise SettingsError(f"{name}={raw} must not be negative")
            return value

        def flag(name: str) -> bool:
            raw = env.get(name, "").strip().lower()
            if raw in ("", "0", "false", "no", "off"):
                return False
            if raw in ("1", "true", "yes", "on"):
                return True
            raise SettingsError(f"{name}={raw!r} is not true or false")

        ignore = env.get("CLASSIFY_COURSE_IGNORE")
        course_ignore = (
            cls.course_ignore
            if ignore is None or not ignore.strip()
            else tuple(part.strip() for part in ignore.split(",") if part.strip())
        )

        return cls(
            scan_dir=Path(text("CLASSIFY_SCAN_DIR", "/scans")),
            database_url=text("CLASSIFY_DATABASE_URL", "sqlite:///./data/classify.db"),
            backend_url=text("CLASSIFY_BACKEND_URL", "").rstrip("/"),
            poll_interval=number("CLASSIFY_POLL_SECONDS", "30", 0),
            min_file_age=number("CLASSIFY_MIN_FILE_AGE_SECONDS", "5", 0),
            children_cache_seconds=number("CLASSIFY_CHILDREN_CACHE_SECONDS", "300", 0),
            timezone=text("TIMEZONE", "Europe/Paris"),
            output_uid=owner("CLASSIFY_OUTPUT_UID"),
            output_gid=owner("CLASSIFY_OUTPUT_GID"),
            course_folders=flag("CLASSIFY_COURSE_FOLDERS"),
            course_ignore=course_ignore,
            trash_days=int(number("CLASSIFY_TRASH_DAYS", "30", 0)),
        )
