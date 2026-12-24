"""Shared FastAPI dependencies for the Family Link module."""

from pathlib import Path

from fastapi import Depends

from app.core.config import settings
from app.services.familylink_client import FamilyLinkClient
from app.services.pause import PausedReader


def get_client() -> FamilyLinkClient:
    return FamilyLinkClient(Path(settings.familylink_module_cookie_file))


def get_reader(client: FamilyLinkClient = Depends(get_client)) -> FamilyLinkClient:  # noqa: B008 - FastAPI DI idiom
    """For every request that only reads: at most one outside call of each kind a minute (ADR-0081)."""
    return PausedReader(client)  # type: ignore[return-value]
