import base64
import json
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Must be set before app.core.config is imported: tests never touch the real
# database, sign-in or .env (whose values would otherwise show up in a failing
# test's output).
_tmp = Path(tempfile.mkdtemp(prefix="steam-tests-"))
os.environ["STEAM_DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["STEAM_MODULE_CREDENTIALS_FILE"] = str(_tmp / "credentials.json")
os.environ["STEAM_MODULE_PIN_FILE"] = str(_tmp / "pin.txt")
(_tmp / ".env").write_text("", encoding="utf-8")
os.environ["KIDS_TADA_ENV_FILE"] = str(_tmp / ".env")
# The key to the sign-in goes beside that .env, never in the household's secrets folder.
(_tmp / "secrets" / "steam").mkdir(parents=True)

import pytest

from app.db.session import Base, SessionLocal, engine

PARENT = "76561190000000001"  # fake SteamIDs, never real accounts
CHILD = "76561190000000002"


def make_jwt(aud=("web",), exp=None, sub=PARENT) -> str:
    """A token with the claims the module reads. Unsigned -- Steam verifies, we never do."""
    exp = exp or datetime.now(UTC) + timedelta(days=100)

    def seg(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    return f"{seg({'typ': 'JWT'})}.{seg({'sub': sub, 'aud': list(aud), 'exp': int(exp.timestamp())})}.c2ln"


def use_children(monkeypatch, *children):
    """`children` is a read-only property, so it's patched on the class (same as
    the Family Link tests)."""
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
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
