"""The module's additive schema repair adds new columns to an existing database."""

from sqlalchemy import create_engine, inspect, text

from app.db.schema import apply_schema


def test_apply_schema_adds_links_to_a_pre_existing_homework_table(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as connection:
        # The homework table as an earlier release created it, without `links`.
        connection.execute(
            text(
                "CREATE TABLE homework (id VARCHAR PRIMARY KEY, child_id VARCHAR NOT NULL, "
                "school_year_id INTEGER NOT NULL, subject_id INTEGER NOT NULL, "
                "description TEXT NOT NULL, due_date DATE NOT NULL, done BOOLEAN NOT NULL, "
                "remote_done BOOLEAN NOT NULL, push_pending BOOLEAN NOT NULL, "
                "completed_at DATETIME, last_seen_at DATETIME NOT NULL, "
                "updated_at DATETIME NOT NULL)"
            )
        )

    statements = apply_schema(engine)

    assert any('"links"' in s for s in statements)
    assert "links" in {c["name"] for c in inspect(engine).get_columns("homework")}
    assert apply_schema(engine) == []  # idempotent
