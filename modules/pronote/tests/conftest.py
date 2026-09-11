import os
import tempfile
from pathlib import Path

# Must be set before app.core.config is imported: the module shares the repo's
# .env, and tests must never touch the real database named in it.
_db_path = Path(tempfile.mkdtemp(prefix="pronote-tests-")) / "test.db"
os.environ["PRONOTE_DATABASE_URL"] = f"sqlite:///{_db_path.as_posix()}"

import pytest

from app.core.config import PronoteChildConfig
from app.db.session import Base, SessionLocal, engine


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
