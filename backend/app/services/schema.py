"""Additive schema repair — the gap `create_all()` leaves (ADR-0025).

`Base.metadata.create_all()` runs at startup and creates any table that does
not exist yet. What it never does is alter a table that already exists, so a
new *column* on an existing model simply never appears on a database that was
created before it. The code then queries a column SQLite does not have and
every request touching that table 500s.

This closes exactly that gap and nothing more: it compares the columns the
models declare against the columns the live database actually has, and issues
`ALTER TABLE ... ADD COLUMN` for the difference. It is deliberately **not** a
migration tool:

* It only ever **adds** columns. Nothing is dropped, renamed, retyped, or
  reordered, so it cannot destroy data.
* The DDL is generated from the project's own SQLAlchemy metadata, never from
  user input. That matters because the Admin app has no authentication
  (ADR-0002 assumes a trusted home network) — an endpoint that ran arbitrary
  SQL would be a very different proposition from one that can only ever make
  the database match the code it already runs.
* It is idempotent: with nothing missing it does nothing.

Anything beyond adding a column (a type change, a new constraint, a backfill)
still needs a real migration tool — see node 7 of the Technical Architecture
diagram.
"""

import logging
from dataclasses import dataclass

from sqlalchemy import Engine, MetaData, inspect, text

from app.db.session import Base
from app.db.session import engine as default_engine

logger = logging.getLogger("uvicorn.error")


@dataclass
class PendingColumn:
    table: str
    column: str
    # The DDL fragment that would be added, shown in Admin so a parent can see
    # exactly what is about to happen rather than trusting a bare button.
    definition: str


@dataclass
class BlockedColumn:
    table: str
    column: str
    reason: str


def _default_sql(column) -> str | None:
    """A SQL literal for this column's default, or None if there isn't a usable one.

    SQLite refuses `ADD COLUMN ... NOT NULL` without a default — there would be
    no value for the existing rows — so a NOT NULL column can only be added
    when we can supply one.
    """
    if column.server_default is not None:
        return str(column.server_default.arg)

    default = column.default
    if default is None or not getattr(default, "is_scalar", False):
        return None

    value = default.arg
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        escaped = value.replace("'", "''")
        return f"'{escaped}'"
    return None


def _model_metadata() -> MetaData:
    """Base.metadata, with every model registered on it.

    Importing app.models is what puts the tables there — without it the
    metadata is empty and this reports a perfectly healthy "nothing missing"
    for a database that is in fact missing everything. Same reason
    db/session.py::init_db does it before create_all().
    """
    from app import models  # noqa: F401 — registers the models on Base

    return Base.metadata


def _definition(column, dialect) -> str | None:
    parts = [f'"{column.name}"', column.type.compile(dialect)]
    if not column.nullable:
        default_sql = _default_sql(column)
        if default_sql is None:
            return None
        parts.append(f"NOT NULL DEFAULT {default_sql}")
    return " ".join(parts)


def inspect_schema(
    engine: Engine | None = None, metadata: MetaData | None = None
) -> tuple[list[PendingColumn], list[BlockedColumn]]:
    """What the models declare that the database is missing.

    Returns (addable, blocked). A blocked column is one this tool refuses to
    add — NOT NULL with no default — because guessing a value for the existing
    rows is exactly the kind of decision a migration tool should make
    explicitly, not something to infer at runtime.
    """
    engine = engine or default_engine
    metadata = metadata if metadata is not None else _model_metadata()
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    addable: list[PendingColumn] = []
    blocked: list[BlockedColumn] = []

    for table in metadata.sorted_tables:
        # Missing tables are create_all()'s job and it runs at every startup.
        if table.name not in existing_tables:
            continue
        live_columns = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in live_columns:
                continue
            definition = _definition(column, engine.dialect)
            if definition is None:
                blocked.append(
                    BlockedColumn(
                        table=table.name,
                        column=column.name,
                        reason="NOT NULL with no default — needs a manual migration",
                    )
                )
            else:
                addable.append(
                    PendingColumn(table=table.name, column=column.name, definition=definition)
                )
    return addable, blocked


def apply_schema(
    engine: Engine | None = None, metadata: MetaData | None = None, only: set[str] | None = None,
) -> list[str]:
    """Add every missing column this tool can add — or, with `only`, just those named
    "table.column". A name that isn't pending is ignored: the statements still come from the
    models, never from the caller. Returns the statements run."""
    engine = engine or default_engine
    addable, _ = inspect_schema(engine, metadata)
    if only is not None:
        addable = [p for p in addable if f"{p.table}.{p.column}" in only]

    statements = [
        f'ALTER TABLE "{pending.table}" ADD COLUMN {pending.definition}' for pending in addable
    ]
    with engine.begin() as connection:
        for statement in statements:
            logger.info("Schema upgrade: %s", statement)
            connection.execute(text(statement))
    return statements
