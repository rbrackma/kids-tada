"""
Shared fixtures — auto-discovered by pytest, no imports needed in test files.

Layout
------
tests/
  conftest.py           ← this file (session-wide + cross-cutting fixtures)
  unit/
    test_coins.py       ← pure service-layer tests, no HTTP
    test_tasks.py
    test_rewards.py
  integration/
    test_api_tasks.py   ← TestClient (real app, in-memory DB)
    test_api_children.py
    test_api_rewards.py

Adding a fixture
----------------
1. Define it here if it's shared across multiple test modules.
2. Keep module-specific fixtures in the test file itself.
3. Mark slow/external fixtures with @pytest.mark.slow and run with: pytest -m slow

DB fixture (enable once SQLAlchemy models exist)
-------------------------------------------------
Uncomment the `db` fixture below and replace `app.db.base.Base` with your
declarative base import. Every test using `db` gets a fresh, rolled-back session.
"""
import os
import tempfile
from pathlib import Path

# Never the household's real .env: its values (passwords, tokens, children's names) would
# otherwise end up in a failing test's output -- pydantic's settings repr prints them all.
# Set before anything imports app.core.config, which reads KIDS_TADA_ENV_FILE once.
_empty_env = Path(tempfile.mkdtemp(prefix="kids-tada-test-env-")) / ".env"
_empty_env.write_text("", encoding="utf-8")
os.environ["KIDS_TADA_ENV_FILE"] = str(_empty_env)

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client() -> "TestClient":
    """FastAPI test client — shared across all tests in a module."""
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db():
    """Clean, isolated DB session per test function (fresh in-memory SQLite)."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app import models  # noqa: F401 — register models on Base before create_all
    from app.db.session import Base

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _fresh_google_tasks_clients():
    """Tests patch `build` with a different fake each time; the reused-client cache in
    gtasks_sync must not hand one test's fake to the next."""
    from app.services.gtasks_sync import clear_service_cache

    clear_service_cache()
    yield
    clear_service_cache()
