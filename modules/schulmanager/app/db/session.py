"""SQLite engine and session factory for the Schulmanager module.

The module owns its own database, separate from the kiosk's. It holds school
data (homework, subjects, school years) that the kiosk consumes over HTTP —
the kiosk's coin ledger stays entirely on the kiosk side.
"""

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.core.config import settings

Base = declarative_base()


def _make_engine():
    url = settings.schulmanager_database_url
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        relative_path = url.removeprefix("sqlite:///")
        Path(relative_path).resolve().parent.mkdir(parents=True, exist_ok=True)
    return create_engine(url, connect_args={"check_same_thread": False})


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    from app import models  # noqa: F401 — register models on Base before create_all
    from app.db.schema import apply_schema

    Base.metadata.create_all(bind=engine)
    apply_schema(engine)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
