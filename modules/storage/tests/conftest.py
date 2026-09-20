import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.children import ChildrenSource
from app.db import Store
from app.main import create_app
from app.service import WatchService
from app.settings import Settings

# What the backend's `GET /config` returns.
BACKEND_CHILDREN = [
    {"id": "lina", "name": "Lina Martin", "color": "#fff", "coin_pool": False},
    {"id": "jade", "name": "Jade Martin", "color": "#000", "coin_pool": False},
]

LINA = "Lina Martin"  # the folder name under the storage root


def make_settings(tmp_path: Path, **overrides: str) -> Settings:
    root = tmp_path / "share"
    root.mkdir(exist_ok=True)
    env = {
        "STORAGE_ROOT": str(root),
        "STORAGE_DATABASE_URL": f"sqlite:///{(tmp_path / 'storage.db').as_posix()}",
        "STORAGE_BACKEND_URL": "http://backend.test",
        "STORAGE_SCAN_SECONDS": "0",  # the tests drive scanning by hand
    }
    env.update(overrides)
    return Settings.from_env(env)


def make_children(rows: list[dict] | None = None) -> ChildrenSource:
    rows = BACKEND_CHILDREN if rows is None else rows
    return ChildrenSource("http://backend.test", fetch=lambda url: rows)


def put(root: Path, rel: str, content: str = "x", age: float = 3600) -> Path:
    """Write a file under `root`, as if the sync engine had finished it `age` seconds ago."""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    then = time.time() - age
    os.utime(path, (then, then))
    return path


def tree(root: Path) -> dict[str, tuple[int, int]]:
    """Every path under `root` with its size and mtime, to prove a scan left it untouched."""
    out = {}
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        out[path.relative_to(root).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return out


def baseline(service: WatchService, scans: int = 2) -> None:
    """Get past the silent first look: the tree must look the same on two scans in a row."""
    for _ in range(scans):
        service.scan_once()


def settle(service: WatchService) -> None:
    """Let a change hold still for the two scans it needs before it is believed."""
    service.scan_once()
    service.scan_once()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def share(settings: Settings) -> Path:
    return settings.root


@pytest.fixture
def lina(share: Path) -> Path:
    folder = share / LINA
    folder.mkdir()
    return folder


@pytest.fixture
def service(settings: Settings):
    store = Store(settings.database_url)
    store.init()
    yield WatchService(settings, store, make_children())
    store.dispose()


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings, make_children())) as client:
        yield client
