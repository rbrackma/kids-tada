"""Shared FastAPI dependencies for the Family Link module."""

from pathlib import Path

from app.core.config import settings
from app.services.familylink_client import FamilyLinkClient


def get_client() -> FamilyLinkClient:
    return FamilyLinkClient(Path(settings.familylink_module_cookie_file))
