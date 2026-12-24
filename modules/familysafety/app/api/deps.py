"""Shared FastAPI dependencies for the Family Safety module."""

from pathlib import Path

from fastapi import Depends

from app.core.config import settings
from app.services.familysafety_client import FamilySafetyClient
from app.services.pause import PausedReader


def credentials_path() -> Path:
    return Path(settings.familysafety_module_credentials_file)


def get_client() -> FamilySafetyClient:
    return FamilySafetyClient(credentials_path())


def get_reader(client: FamilySafetyClient = Depends(get_client)) -> FamilySafetyClient:  # noqa: B008 - FastAPI DI idiom
    """For every request that only reads: at most one outside call of each kind a minute (ADR-0081)."""
    return PausedReader(client)  # type: ignore[return-value]
