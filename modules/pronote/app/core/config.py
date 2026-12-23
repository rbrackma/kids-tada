"""Configuration for the Pronote homework-provider module.

The logins are entered in Admin and kept encrypted in this module's database (ADR-0071,
``app/services/logins.py``). Nothing about a child is read from .env.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(
    os.environ.get("KIDS_TADA_ENV_FILE") or Path(__file__).resolve().parents[4] / ".env"
)


@dataclass
class PronoteChildConfig:
    id: str
    name: str
    url: str
    username: str
    password: str = field(repr=False)
    # EduConnect profile: "eleve" for a student account, "responsable" for a parent one.
    type_user: str = "eleve"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # Deliberately NOT named DATABASE_URL: the module shares the repo's single
    # .env with the kiosk backend, and an unprefixed name would silently adopt
    # the kiosk's own database instead of keeping its own.
    pronote_database_url: str = "sqlite:///./data/pronote.db"
    timezone: str = "Europe/Paris"

    # How often to pull homework from Pronote. Each run is a full ENT login, so
    # this is deliberately far less chatty than the Google Tasks poll.
    pronote_sync_interval_seconds: int = 1800

    # Window of homework to keep in sync, relative to today.
    pronote_lookback_days: int = 7
    pronote_lookahead_days: int = 30

    @property
    def secrets_dir(self) -> Path:
        """Beside .env, so in the deployment folder: /app/secrets/pronote in the container."""
        return ENV_FILE.parent / "secrets" / "pronote"


settings = Settings()
