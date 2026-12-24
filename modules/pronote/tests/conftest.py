import os
import tempfile
from pathlib import Path

# Must be set before app.core.config is imported: the module shares the repo's
# .env, and tests must never touch the real database named in it.
_db_path = Path(tempfile.mkdtemp(prefix="pronote-tests-")) / "test.db"
os.environ["PRONOTE_DATABASE_URL"] = f"sqlite:///{_db_path.as_posix()}"
# Never the household's real .env: its values (passwords, tokens, children's names) would
# otherwise end up in a failing test's output -- pydantic's settings repr prints them all.
# Set before anything imports app.core.config, which reads KIDS_TADA_ENV_FILE once.
_empty_env = Path(tempfile.mkdtemp(prefix="kids-tada-test-env-")) / ".env"
_empty_env.write_text("", encoding="utf-8")
os.environ["KIDS_TADA_ENV_FILE"] = str(_empty_env)
# The key to the logins goes beside that .env, never in the household's secrets folder.
(_empty_env.parent / "secrets" / "pronote").mkdir(parents=True)

import pytest

from app.core.config import PronoteChildConfig
from app.db.session import Base, SessionLocal, engine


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


@pytest.fixture
def child():
    return PronoteChildConfig(
        id="child1",
        name="Lina",
        url="https://example.test/pronote/eleve.html",
        username="t.test",
        password="secret",
    )
