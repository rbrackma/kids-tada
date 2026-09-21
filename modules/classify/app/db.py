"""SQLite storage for the classify container.

Its own database, separate from the kiosk's: what the system *proposed* for a scan is
this module's business, and the kiosk only ever sees it over HTTP.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

# A document is waiting for a decision, has been filed, has left the folder on its own, or has
# been put in the trash (ADR-0040) — where it stays, restorable, until it ages out.
PENDING = "pending"
FILED = "filed"
GONE = "gone"
TRASHED = "trashed"


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    # A hash of the filename: stable across restarts, and safe to put in a URL.
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), index=True)
    state: Mapped[str] = mapped_column(String(16), default=PENDING, index=True)

    # What the classifier decided (see classifier.py). Kept, not recomputed, so a proposal
    # does not change under a child's finger between two looks at the kiosk.
    status: Mapped[str] = mapped_column(String(16))
    child_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # True once a parent has set `child_id` by hand from Admin, overriding the guess.
    # A locked child survives a rule change or reclassify; only a fresh scan of the same
    # filename (state was filed or gone) starts over and clears it.
    child_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    subject: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    doc_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    alternatives: Mapped[list] = mapped_column(JSON, default=list)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    text_chars: Mapped[int] = mapped_column(Integer, default=0)

    scanned_at: Mapped[datetime] = mapped_column(DateTime)  # UTC, naive
    classified_at: Mapped[datetime] = mapped_column(DateTime)

    # Where it went, and what the child actually chose. Comparing `filed_subject` with
    # `subject` is how a wrong guess shows up later, when the rules are tuned.
    filed_subject: Mapped[str | None] = mapped_column(String(64), nullable=True)
    filed_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    filed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class DocumentHint(Base):
    """What a child can be told about a waiting document, beyond its subject.

    A table of its own so `documents` does not change: a new column would leave a running
    deployment failing until a schema upgrade is run (ADR-0025), a new table is created at
    start-up. Only ever holds words from a course's vocabulary — see `Classification.topics`.
    """

    __tablename__ = "document_hints"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # the document's id
    topics: Mapped[list] = mapped_column(JSON, default=list)


class RuleOverrides(Base):
    """The household's edits to the built-in rules, as one JSON document.

    A single row (id 1) holding the same shape a `classify.toml` does — see rules.py —
    so a rule change made in Admin and one made in the file mean exactly the same thing.
    """

    __tablename__ = "rule_overrides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class CourseOverrides(Base):
    """A parent's corrections to which folders a subject files into, per child (ADR-0039).

    A single row (id 1) holding `{child_id: {subject: [folder, ...]}}`. Only the *edits* are
    stored: the suggestion is recomputed from the folders on disk each time, so a new school
    year's folders are suggested afresh and an edit only outlives a folder that still exists.
    """

    __tablename__ = "course_overrides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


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
