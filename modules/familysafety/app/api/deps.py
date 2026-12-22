"""Shared FastAPI dependencies for the Family Safety module."""

from pathlib import Path

from app.core.config import settings
from app.services.familysafety_client import FamilySafetyClient


def credentials_path() -> Path:
    return Path(settings.familysafety_module_credentials_file)


def get_client() -> FamilySafetyClient:
    return FamilySafetyClient(credentials_path())
