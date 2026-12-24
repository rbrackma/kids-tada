"""Admin's switch for the kiosk's year in review, and what the kiosk is told (ADR-0064)."""
from datetime import date, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import ChildConfig, settings
from app.db.session import Base, get_db
from app.main import app
from app.models import CoinTransaction
from app.services import stats


@pytest.fixture(autouse=True)
def private_db(monkeypatch):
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
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [ChildConfig("child1", "Lina", "", "#000000", "t.json")])
    monkeypatch.setattr(stats, "today_local", lambda: date(2026, 12, 26))
    with session_factory() as session:
        session.add(CoinTransaction(child_id="child1", amount=3, reason="task", created_at=datetime(2026, 5, 4, 12)))
        session.commit()
    yield
    app.dependency_overrides.pop(get_db, None)


def test_the_switch_reaches_the_kiosk(client):
    assert client.get("/admin/year-review-card").json() == {"enabled": False}
    assert client.get("/kiosk/children/child1/year-review").json() == {"card": None}
    assert client.put("/admin/year-review-card", json={"enabled": True}).json() == {"enabled": True}
    assert client.get("/admin/year-review-card").json() == {"enabled": True}
    card = client.get("/kiosk/children/child1/year-review").json()["card"]
    assert card["year"] == 2026 and card["coins"]["earned"] == 3


def test_an_unknown_child_is_refused(client):
    client.put("/admin/year-review-card", json={"enabled": True})
    assert client.get("/kiosk/children/nobody/year-review").status_code == 404
