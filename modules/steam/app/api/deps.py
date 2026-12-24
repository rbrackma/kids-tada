"""Shared FastAPI dependencies for the Steam module."""

from pathlib import Path

from fastapi import Depends

from app.core.config import settings
from app.services.pause import PausedReader
from app.services.secret_file import SecretUnreadable, read_secret
from app.services.steam_client import SteamClient


def get_client() -> SteamClient:
    return SteamClient(Path(settings.steam_module_credentials_file))


def get_reader(client: SteamClient = Depends(get_client)) -> SteamClient:  # noqa: B008 - FastAPI DI idiom
    """For every request that only reads: at most one outside call of each kind a minute (ADR-0081)."""
    return PausedReader(client)  # type: ignore[return-value]


def read_pin() -> str | None:
    """The Family PIN, if a parent stored one (POST /admin/pin) -- never logged."""
    path = Path(settings.steam_module_pin_file)
    if not path.exists():
        return None
    try:
        return read_secret(path).strip() or None
    except SecretUnreadable:
        return None
