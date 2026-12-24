"""GET /memory on a private in-memory database (never the local dev DB)."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app
from app.services.memory import BACKEND, take_sample


@pytest.fixture
def private_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)

    def override():
        db = session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    try:
        yield TestClient(app), session
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_memory_report(private_client, monkeypatch):
    monkeypatch.setattr("app.api.memory.nas_total_mib", lambda: 3780)
    client, session = private_client
    db = session()
    take_sample(db, {BACKEND: 180}, now=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1))
    db.close()

    body = client.get("/memory").json()
    assert body["keep_days"] == 90 and body["summary_days"] == 7 and body["total_mib"] == 3780
    (backend,) = body["containers"]
    assert backend["container"] == BACKEND and backend["latest_mib"] == 180


def test_memory_history(private_client):
    client, session = private_client
    db = session()
    take_sample(db, {BACKEND: 180}, now=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1))
    db.close()

    body = client.get("/memory/history", params={"days": 7}).json()
    assert body["step_seconds"] == 3600 and body["end"] - body["start"] == 7 * 86400 and body["keep_days"] == 90
    (backend,) = body["containers"]
    assert backend["container"] == BACKEND and backend["points"][0][1:] == [180, 180, 180]
    assert client.get("/memory/history", params={"days": -1}).status_code == 422


def test_a_parent_chooses_how_long(private_client):
    client, _ = private_client
    assert client.put("/admin/memory/keep-days", json={"keep_days": 365}).status_code == 200
    assert client.get("/memory").json()["keep_days"] == 365
    for days in (6, 3651):
        assert client.put("/admin/memory/keep-days", json={"keep_days": days}).status_code == 422
