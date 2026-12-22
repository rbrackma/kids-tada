"""SQLite engine and session factory.

`DATABASE_URL` is resolved relative to the process's working directory —
`backend/` locally, `/app` in the container — matching how the sqlite:///./...
path in .env.example is meant to be interpreted in both environments.
"""
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.core.config import settings

Base = declarative_base()


def _make_engine():
    url = settings.database_url
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        relative_path = url.removeprefix("sqlite:///")
        Path(relative_path).resolve().parent.mkdir(parents=True, exist_ok=True)
    return create_engine(url, connect_args={"check_same_thread": False})


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    from app import models  # noqa: F401 — register models on Base before create_all
    from app.db.secret_store import encrypt_plain_secrets

    Base.metadata.create_all(bind=engine)
    encrypt_plain_secrets(engine)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
