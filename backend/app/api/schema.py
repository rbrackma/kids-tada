"""Schema status and additive repair, for the Admin app (ADR-0025).

The upgrade endpoint can only add columns the running code already declares —
the DDL comes from this project's own SQLAlchemy metadata, never from the
request. That is what makes it safe to expose on an app with no auth model
(ADR-0002): the worst an unexpected caller can achieve is to make the database
match the code it is already running, or nothing at all.
"""

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.services.schema import apply_schema, inspect_schema

router = APIRouter(prefix="/admin/schema", tags=["schema"])
kiosk_router = APIRouter(prefix="/kiosk/database", tags=["schema"])


class PendingColumnOut(BaseModel):
    table: str
    column: str
    definition: str


class BlockedColumnOut(BaseModel):
    table: str
    column: str
    reason: str


class SchemaStatusOut(BaseModel):
    up_to_date: bool
    pending: list[PendingColumnOut]
    # Columns this tool will not add on its own — surfaced rather than hidden,
    # since they are the case that still needs a human.
    blocked: list[BlockedColumnOut]


class SchemaUpgradeOut(BaseModel):
    applied: list[str]
    up_to_date: bool
    blocked: list[BlockedColumnOut]


@router.get("", response_model=SchemaStatusOut)
def schema_status() -> SchemaStatusOut:
    pending, blocked = inspect_schema()
    return SchemaStatusOut(
        up_to_date=not pending and not blocked,
        pending=[PendingColumnOut(**vars(p)) for p in pending],
        blocked=[BlockedColumnOut(**vars(b)) for b in blocked],
    )


@router.post("/upgrade", response_model=SchemaUpgradeOut)
def upgrade_schema(
    change: list[str] | None = Query(default=None),  # noqa: B008 - FastAPI query idiom
) -> SchemaUpgradeOut:
    """Adds every pending column, or only the `change=table.column` ones given."""
    applied = apply_schema(only=set(change) if change else None)
    pending, blocked = inspect_schema()
    return SchemaUpgradeOut(
        applied=applied,
        up_to_date=not pending and not blocked,
        blocked=[BlockedColumnOut(**vars(b)) for b in blocked],
    )


# ─── The kiosk's copy (ADR-0025, "From the kiosk") ────────────────────────────────
#
# A database left behind by an update is shown on the kiosk, where a parent sees it, with
# a button per change and one for all. Safe on a child's screen (ADR-0049): the repair only
# adds what the running code declares, never deletes, and pressing it twice does nothing.
# No SQL is shown there — only which field of which table.


class KioskChangeOut(BaseModel):
    id: str  # "table.column", what POST /kiosk/database/update takes
    table: str
    column: str


class KioskDatabaseOut(BaseModel):
    up_to_date: bool
    changes: list[KioskChangeOut]
    # Needs a person: the kiosk explains, with no button.
    manual: list[KioskChangeOut]


def _kiosk_status() -> KioskDatabaseOut:
    pending, blocked = inspect_schema()
    return KioskDatabaseOut(
        up_to_date=not pending and not blocked,
        changes=[KioskChangeOut(id=f"{p.table}.{p.column}", table=p.table, column=p.column) for p in pending],
        manual=[KioskChangeOut(id=f"{b.table}.{b.column}", table=b.table, column=b.column) for b in blocked],
    )


@kiosk_router.get("", response_model=KioskDatabaseOut)
def kiosk_database_status() -> KioskDatabaseOut:
    return _kiosk_status()


@kiosk_router.post("/update", response_model=KioskDatabaseOut)
def kiosk_database_update(
    change: list[str] | None = Query(default=None),  # noqa: B008 - FastAPI query idiom
) -> KioskDatabaseOut:
    """Applies the `change=table.column` ones given, or all of them without any."""
    apply_schema(only=set(change) if change else None)
    return _kiosk_status()
