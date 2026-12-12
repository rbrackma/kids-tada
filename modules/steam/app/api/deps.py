"""Shared FastAPI dependencies for the Steam module."""

from pathlib import Path

from app.core.config import settings
from app.services.steam_client import SteamClient


def get_client() -> SteamClient:
    return SteamClient(Path(settings.steam_module_credentials_file))


def read_pin() -> str | None:
    """The Family PIN, if a parent stored one (POST /admin/pin) -- never logged."""
    path = Path(settings.steam_module_pin_file)
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8").strip() or None
