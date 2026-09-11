"""Schema status and additive repair, for the Admin app (ADR-0025).

The upgrade endpoint can only add columns the running code already declares —
the DDL comes from this project's own SQLAlchemy metadata, never from the
request. That is what makes it safe to expose on an app with no auth model
(ADR-0002): the worst an unexpected caller can achieve is to make the database
match the code it is already running, or nothing at all.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.services.schema import apply_schema, inspect_schema

router = APIRouter(prefix="/admin/schema", tags=["schema"])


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
def upgrade_schema() -> SchemaUpgradeOut:
    applied = apply_schema()
    pending, blocked = inspect_schema()
    return SchemaUpgradeOut(
        applied=applied,
        up_to_date=not pending and not blocked,
        blocked=[BlockedColumnOut(**vars(b)) for b in blocked],
    )
