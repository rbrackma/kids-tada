"""Additive schema repair for this module's own database (ADR-0025).

`Store.init()` runs `Base.metadata.create_all()` at startup, which creates any *table*
that does not exist yet — fine for a fresh install, but it never adds a *column* to a
table an existing deployment already has. A release that adds a column (as `child_manual`
does) would otherwise leave every such deployment querying a column SQLite does not have,
with every request touching `documents` failing.

This mirrors the backend's `app.services.schema` (see its docstring for the reasoning and
its constraints — additive only, DDL from this module's own metadata, `NOT NULL` with no
default reported rather than guessed) rather than importing it: the two modules do not
share a dependency and each has its own small `Base`.
"""

from dataclasses import dataclass

from sqlalchemy import Engine, MetaData, inspect, text

from .db import Base


@dataclass
class PendingColumn:
    table: str
    column: str
    definition: str


@dataclass
class BlockedColumn:
    table: str
    column: str
    reason: str


def _default_sql(column) -> str | None:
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


def _definition(column, dialect) -> str | None:
    parts = [f'"{column.name}"', column.type.compile(dialect)]
    if not column.nullable:
        default_sql = _default_sql(column)
        if default_sql is None:
            return None
        parts.append(f"NOT NULL DEFAULT {default_sql}")
    return " ".join(parts)


def inspect_schema(
    engine: Engine, metadata: MetaData | None = None
) -> tuple[list[PendingColumn], list[BlockedColumn]]:
    """What the models declare that the live database is missing. See module docstring."""
    metadata = metadata if metadata is not None else Base.metadata
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    addable: list[PendingColumn] = []
    blocked: list[BlockedColumn] = []

    for table in metadata.sorted_tables:
        if table.name not in existing_tables:
            continue  # create_all()'s job, run at every startup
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


def apply_schema(engine: Engine, metadata: MetaData | None = None) -> list[str]:
    """Add every missing column this tool can add. Returns the statements run."""
    addable, _ = inspect_schema(engine, metadata)

    statements = [
        f'ALTER TABLE "{pending.table}" ADD COLUMN {pending.definition}' for pending in addable
    ]
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
    return statements
