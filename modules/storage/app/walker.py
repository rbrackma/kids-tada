"""Read a folder tree without touching it.

Everything here is `os.scandir` and `stat`: nothing opens a file, and nothing writes. That is
the module's central promise (ADR-0038) — it is mounted read-only *and* it never asks to write.
"""

import fnmatch
import os
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Seen:
    """A file as it is on disk right now."""

    size: int
    mtime_ns: int


def is_ignored(name: str, patterns: Collection[str]) -> bool:
    """Whether a file or folder name matches an ignore pattern, ignoring case."""
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern.lower()) for pattern in patterns)


def walk(folder: Path, ignore: Collection[str], max_files: int) -> tuple[dict[str, Seen], bool]:
    """Every file under `folder` as `{path relative to folder, with "/" : Seen}`.

    Returns the files and whether the cap cut the walk short. An ignored name is skipped at any
    depth, and an ignored *folder* is not entered at all. Symbolic links are skipped, files and
    folders alike: a link inside a synced tree must not lead the walk somewhere else, or round
    in a circle. A folder that cannot be read is skipped rather than failing the whole scan.
    """
    found: dict[str, Seen] = {}
    pending = [(folder, "")]
    while pending:
        current, prefix = pending.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            if is_ignored(entry.name, ignore):
                continue
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append((Path(entry.path), f"{prefix}{entry.name}/"))
                elif entry.is_file(follow_symlinks=False):
                    if len(found) >= max_files:
                        return found, True
                    stat = entry.stat(follow_symlinks=False)
                    found[f"{prefix}{entry.name}"] = Seen(stat.st_size, stat.st_mtime_ns)
            except OSError:
                continue
    return found, False
