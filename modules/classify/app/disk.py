"""How much disk space this container takes, read from inside: nothing here needs Docker (ADR-0086).

The same file in the backend and in every module with a container of its own; a test compares them."""
import os
from functools import lru_cache
from pathlib import Path

# What SQLite keeps beside its file while it writes.
_BESIDE = ("-wal", "-shm", "-journal")


def _size(path: str) -> int:
    try:
        return os.lstat(path).st_size
    except OSError:
        return 0  # gone meanwhile, or not ours to look at


@lru_cache(maxsize=1)
def program_bytes() -> int | None:
    """The container without its folders of the NAS: system, Python, libraries, Kids-TaDa. It doesn't change
    while the container runs, so it is counted once. None off Linux."""
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return None
    elsewhere = {line.split()[4] for line in lines} - {"/"}
    total = 0
    for folder, folders, files in os.walk("/"):
        folders[:] = [name for name in folders if os.path.join(folder, name) not in elsewhere]
        total += sum(_size(path) for name in files if (path := os.path.join(folder, name)) not in elsewhere)
    return total


def disk(data: str = "data") -> dict:
    """`databases`: each database file and its size. `files_bytes`: the rest of the data folder."""
    databases: dict[str, int] = {}
    files = 0
    for folder, _, names in os.walk(data):
        for name in names:
            size = _size(os.path.join(folder, name))
            base = next((name.removesuffix(end) for end in _BESIDE if name.endswith(end)), name)
            if base.endswith(".db"):
                databases[base] = databases.get(base, 0) + size
            else:
                files += size
    return {"databases": databases, "files_bytes": files, "program_bytes": program_bytes()}
