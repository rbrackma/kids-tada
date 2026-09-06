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
