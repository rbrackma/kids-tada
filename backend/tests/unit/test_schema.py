"""Additive schema repair (ADR-0025).

The headline case is real: `homework_completions` shipped in one release and
gained `undone_at` / `times_awarded` in the next, which `create_all()` will
never add to a database that already has the table.
"""

import pytest
from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    inspect,
    text,
)

from app import models  # noqa: F401 — registers the models on Base
from app.db.session import Base
from app.services.schema import apply_schema, inspect_schema


def init_db_into(engine) -> None:
    Base.metadata.create_all(engine)


# The shape homework_completions had before ADR-0024 added its two columns.
LEGACY_HOMEWORK_COMPLETIONS = """
CREATE TABLE homework_completions (
    id VARCHAR NOT NULL PRIMARY KEY,
    child_id VARCHAR NOT NULL,
    subject VARCHAR NOT NULL,
    due_date DATE NOT NULL,
    coins_awarded INTEGER NOT NULL,
    ahead_of_horizon BOOLEAN NOT NULL,
    completed_at DATETIME NOT NULL
)
"""


@pytest.fixture
def legacy_engine(tmp_path):
    """A database stuck on the pre-ADR-0024 shape, with a row already in it."""
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as connection:
        connection.execute(text(LEGACY_HOMEWORK_COMPLETIONS))
        connection.execute(
            text(
                "INSERT INTO homework_completions "
                "(id, child_id, subject, due_date, coins_awarded, ahead_of_horizon, completed_at) "
                "VALUES ('hw-1', 'child1', 'FRANCAIS', '2026-09-14', 2, 1, '2026-09-11 10:00:00')"
            )
        )
    return engine


def columns_of(engine, table: str) -> set[str]:
    return {c["name"] for c in inspect(engine).get_columns(table)}


class TestDetection:
    def test_a_database_matching_the_models_has_nothing_pending(self, tmp_path):
        engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
        init_db_into(engine)

        # Guard against a vacuous pass: empty metadata would also report
        # "nothing pending" for a database missing everything.
        assert "homework_completions" in inspect(engine).get_table_names()

        pending, blocked = inspect_schema(engine)

        assert pending == []
        assert blocked == []

    def test_the_missing_homework_columns_are_found(self, legacy_engine):
        pending, blocked = inspect_schema(legacy_engine)

        found = {(p.table, p.column) for p in pending}
        assert ("homework_completions", "undone_at") in found
        assert ("homework_completions", "times_awarded") in found
        assert blocked == []

    def test_a_not_null_column_keeps_its_default_in_the_ddl(self, legacy_engine):
        """SQLite refuses ADD COLUMN NOT NULL without one — the existing rows
        would have no value."""
        pending, _ = inspect_schema(legacy_engine)

        times_awarded = next(p for p in pending if p.column == "times_awarded")
        assert "NOT NULL" in times_awarded.definition
        assert "DEFAULT 0" in times_awarded.definition

    def test_a_missing_table_is_left_to_create_all(self, legacy_engine):
        """Only homework_completions exists in the legacy database; the other
        models' tables are absent and must not be reported as missing columns."""
        pending, blocked = inspect_schema(legacy_engine)

        tables = {p.table for p in pending} | {b.table for b in blocked}
        assert tables == {"homework_completions"}


class TestApplying:
    def test_the_columns_are_added(self, legacy_engine):
        apply_schema(legacy_engine)

        assert {"undone_at", "times_awarded"} <= columns_of(legacy_engine, "homework_completions")
        assert inspect_schema(legacy_engine) == ([], [])

    def test_existing_rows_survive_and_get_the_default(self, legacy_engine):
        apply_schema(legacy_engine)

        with legacy_engine.begin() as connection:
            row = connection.execute(
                text("SELECT id, coins_awarded, undone_at, times_awarded FROM homework_completions")
            ).one()
        assert row.id == "hw-1"
        assert row.coins_awarded == 2  # untouched
        assert row.undone_at is None
        assert row.times_awarded == 0

    def test_running_it_again_does_nothing(self, legacy_engine):
        apply_schema(legacy_engine)

        assert apply_schema(legacy_engine) == []

    def test_it_never_drops_a_column_the_models_no_longer_have(self, tmp_path):
        """An extra column in the database is left alone — this tool adds, and
        only adds."""
        engine = create_engine(f"sqlite:///{tmp_path / 'extra.db'}")
        Base.metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE homework_completions ADD COLUMN legacy_note VARCHAR")
            )

        apply_schema(engine)

        assert "legacy_note" in columns_of(engine, "homework_completions")


class TestBlocked:
    def test_a_not_null_column_with_no_default_is_refused_not_guessed(self, tmp_path):
        """Inventing a value for existing rows is a migration decision, not
        something to infer at runtime."""
        engine = create_engine(f"sqlite:///{tmp_path / 'blocked.db'}")
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE widget (id INTEGER PRIMARY KEY)"))

        metadata = MetaData()
        Table(
            "widget",
            metadata,
            Column("id", Integer, primary_key=True),
            Column("owner", String, nullable=False),  # no default
            Column("noted_at", DateTime, nullable=True),
        )

        pending, blocked = inspect_schema(engine, metadata)

        assert [b.column for b in blocked] == ["owner"]
        assert [p.column for p in pending] == ["noted_at"]

    def test_a_blocked_column_does_not_stop_the_others(self, tmp_path):
        engine = create_engine(f"sqlite:///{tmp_path / 'mixed.db'}")
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE widget (id INTEGER PRIMARY KEY)"))

        metadata = MetaData()
        Table(
            "widget",
            metadata,
            Column("id", Integer, primary_key=True),
            Column("owner", String, nullable=False),
            Column("noted_at", DateTime, nullable=True),
        )

        applied = apply_schema(engine, metadata)

        assert len(applied) == 1
        assert "noted_at" in columns_of(engine, "widget")
        assert "owner" not in columns_of(engine, "widget")


class TestOneChangeAtATime:
    """The kiosk offers a button per change as well as one for all (ADR-0025)."""

    def test_only_the_named_column_is_added(self, legacy_engine):
        applied = apply_schema(legacy_engine, only={"homework_completions.undone_at"})

        assert len(applied) == 1
        assert "undone_at" in columns_of(legacy_engine, "homework_completions")
        assert "times_awarded" not in columns_of(legacy_engine, "homework_completions")

    def test_a_name_that_is_not_pending_does_nothing(self, legacy_engine):
        assert apply_schema(legacy_engine, only={"children; DROP TABLE x", "homework_completions.nope"}) == []
        pending, _ = inspect_schema(legacy_engine)
        assert {"undone_at", "times_awarded"} <= {p.column for p in pending}


class TestKioskEndpoints:
    def test_status_then_one_then_the_rest(self, legacy_engine, monkeypatch):
        from fastapi.testclient import TestClient

        from app.api import schema as api
        from app.main import app

        monkeypatch.setattr(api, "inspect_schema", lambda: inspect_schema(legacy_engine))
        monkeypatch.setattr(api, "apply_schema", lambda only=None: apply_schema(legacy_engine, only=only))
        client = TestClient(app)

        status = client.get("/kiosk/database").json()
        ids = [c["id"] for c in status["changes"]]
        assert status["up_to_date"] is False and "homework_completions.undone_at" in ids
        assert "ALTER" not in str(status)  # no SQL on a child's screen

        after_one = client.post("/kiosk/database/update", params={"change": "homework_completions.undone_at"}).json()
        assert "homework_completions.undone_at" not in [c["id"] for c in after_one["changes"]]
        assert len(after_one["changes"]) == len(ids) - 1

        after_all = client.post("/kiosk/database/update").json()
        assert after_all == {"up_to_date": True, "changes": [], "manual": []}
