import os
import tempfile
from pathlib import Path

# Must be set before app.core.config is imported: tests never touch the real
# database, sign-in or .env.
_tmp = Path(tempfile.mkdtemp(prefix="familysafety-tests-"))
os.environ["FAMILYSAFETY_DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["FAMILYSAFETY_MODULE_CREDENTIALS_FILE"] = str(_tmp / "credentials.json")
(_tmp / ".env").write_text("", encoding="utf-8")
os.environ["KIDS_TADA_ENV_FILE"] = str(_tmp / ".env")
# The key to the sign-in goes beside that .env, never in the household's secrets folder.
(_tmp / "secrets" / "familysafety").mkdir(parents=True)

import pytest

from app.db.session import Base, SessionLocal, engine

PARENT = "9000000000000001"  # made-up ids, never real accounts
CHILD = "9000000000000002"


def use_children(monkeypatch, *children):
    """`children` is a read-only property, so it's patched on the class."""
    from app.core.config import Settings

    monkeypatch.setattr(Settings, "children", property(lambda self: list(children)))
    monkeypatch.setattr(Settings, "child", lambda self, cid: next((c for c in children if c.id == cid), None))


@pytest.fixture(autouse=True)
def no_pause_left():
    """No test gets an answer kept by the one before it (ADR-0081)."""
    from app.services import pause as module

    module.pause.__init__()


@pytest.fixture
def db():
    from app import models  # noqa: F401 - registers the tables

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
