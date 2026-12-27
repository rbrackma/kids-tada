"""GET/PUT /admin/language, and GET /config carrying it (ADR-0051)."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app


@pytest.fixture(autouse=True)
def private_db():
    """A private in-memory database, so saving a language never touches a real one."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.pop(get_db, None)


def test_language_round_trips_and_reaches_config(client):
    assert client.get("/admin/language").json() == {"language": "fr", "languages": ["fr", "en", "de", "nl"]}

    response = client.put("/admin/language", json={"language": "de"})

    assert response.status_code == 200
    assert response.json()["language"] == "de"
    assert client.get("/config").json()["language"] == "de"


def test_an_unsupported_language_is_refused(client):
    response = client.put("/admin/language", json={"language": "es"})

    assert response.status_code == 422
    assert client.get("/config").json()["language"] == "fr"
