import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.children import ChildrenSource
from app.db import Store
from app.main import create_app
from app.rules import Child, RuleSet, default_rules
from app.service import DocumentService
from app.settings import Settings

from .pdfs import write_pdf

LINA = Child("lina", ("Lina Martin",))
JADE = Child("jade", ("Jade Martin", "Jaja"))

MATHS_FOR_LINA = (
    "Contrôle de mathématiques n°3\nNom : MARTIN Lina\n"
    "Exercice 1 : résoudre les équations suivantes.\n"
    "Exercice 2 : calculer l'aire du triangle ABC."
)
CANTEEN_LETTER = (
    "Chers parents,\nla facture de cantine de novembre est disponible.\n"
    "Inscription à la restauration scolaire."
)

# What the backend's `GET /config` returns.
BACKEND_CHILDREN = [
    {"id": "lina", "name": "Lina Martin", "color": "#fff", "coin_pool": False},
    {"id": "jade", "name": "Jade Martin", "color": "#000", "coin_pool": False},
]


@pytest.fixture
def rules() -> RuleSet:
    """The built-in words, and two siblings who share a surname."""
    return default_rules([LINA, JADE])


# --- the service and API ---------------------------------------------------------------


def make_settings(tmp_path: Path, **overrides: str) -> Settings:
    scan_dir = tmp_path / "scans"
    scan_dir.mkdir(exist_ok=True)
    env = {
        "CLASSIFY_SCAN_DIR": str(scan_dir),
        "CLASSIFY_DATABASE_URL": f"sqlite:///{(tmp_path / 'classify.db').as_posix()}",
        "CLASSIFY_BACKEND_URL": "http://backend.test",
        "CLASSIFY_POLL_SECONDS": "0",  # the tests drive scanning by hand
        "CLASSIFY_MIN_FILE_AGE_SECONDS": "0",
    }
    env.update(overrides)
    return Settings.from_env(env)


def make_children(rows: list[dict] | None = None) -> ChildrenSource:
    rows = BACKEND_CHILDREN if rows is None else rows
    return ChildrenSource("http://backend.test", fetch=lambda url: rows)


def scan(settings: Settings, name: str, text: str, age_seconds: float = 60) -> Path:
    """Drop a scanned PDF into the folder, as if the scan module had just finished it."""
    path = write_pdf(settings.scan_dir / name, [text])
    then = time.time() - age_seconds
    os.utime(path, (then, then))
    return path


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def service(settings: Settings):
    store = Store(settings.database_url)
    store.init()
    yield DocumentService(settings, store, make_children())
    store.dispose()


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings, make_children())) as client:
        yield client
