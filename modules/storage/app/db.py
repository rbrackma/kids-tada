"""SQLite storage for the storage container.

Its own database. It holds what each child's folder looked like at the last settled scan (so the
next one can say what changed) and the list of changes Admin shows. It never holds file contents,
and nothing in it is needed to recover anything: OneDrive and the folder are the truth.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import BigInteger, DateTime, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

NEW = "new"
UPDATED = "updated"
REMOVED = "removed"


class Base(DeclarativeBase):
    pass


class WatchedFile(Base):
    """One file as it was at the last scan that found it settled."""

    __tablename__ = "watched_files"

    child_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rel_path: Mapped[str] = mapped_column(String(1024), primary_key=True)
    size: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime)
    last_changed_at: Mapped[datetime] = mapped_column(DateTime)


class Event(Base):
    """A change a parent may want to see: a file that appeared, changed or went away."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    child_id: Mapped[str] = mapped_column(String(64), index=True)
    rel_path: Mapped[str] = mapped_column(String(1024))
    kind: Mapped[str] = mapped_column(String(16))
    # The size after the change; None for a removal.
    size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, index=True)  # UTC, naive


class Baseline(Base):
    """A child whose folder has been recorded as "already there".

    Until it exists, what is found is recorded silently. Otherwise the first look at a folder
    that has just finished syncing 400 files would announce all 400 as new.
    """

    __tablename__ = "baselines"

    child_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    baselined_at: Mapped[datetime] = mapped_column(DateTime)


class Store:
    def __init__(self, url: str) -> None:
        self._url = url
        self._engine = create_engine(url, connect_args={"check_same_thread": False})
        self._sessions = sessionmaker(bind=self._engine, expire_on_commit=False)

    @property
    def engine(self):
        return self._engine

    def init(self) -> None:
        if self._url.startswith("sqlite:///") and not self._url.startswith("sqlite:////"):
            Path(self._url.removeprefix("sqlite:///")).resolve().parent.mkdir(
                parents=True, exist_ok=True
            )
        Base.metadata.create_all(self._engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        with self._sessions() as session:
            yield session

    def dispose(self) -> None:
        self._engine.dispose()
