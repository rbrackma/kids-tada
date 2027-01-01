"""Configuration for the Schulmanager Online homework-provider module.

The logins are entered in Admin and kept encrypted in this module's database (ADR-0071,
``app/services/logins.py``). Nothing about a child is read from .env.

A parent account in Schulmanager sees every child it is linked to, so several children usually
share one login, told apart by ``student`` (the child's first name as Schulmanager spells it, or
its numeric student id). The module logs in once per distinct account, not once per child.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(
    os.environ.get("KIDS_TADA_ENV_FILE") or Path(__file__).resolve().parents[4] / ".env"
)

# German grades come in two systems: "noten" (1 to 6, 1 best, with + and -) in
# most classes, "punkte" (0 to 15, 15 best) in the Oberstufe.
GRADE_SCALES = ("noten", "punkte")


@dataclass
class SchulmanagerChildConfig:
    id: str
    name: str
    email: str
    password: str = field(repr=False)
    # Which of the account's students this is: a first name or a numeric id.
    # Empty means "the only student on the account".
    student: str = ""
    # Only needed when one login belongs to several schools (Schulmanager then
    # answers with a list of accounts instead of logging in). Holds the picked account's id,
    # which the login sends as userId.
    institution_id: int | None = None
    grade_scale: str = "noten"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # Deliberately NOT named DATABASE_URL — see modules/pronote's config.py.
    schulmanager_database_url: str = "sqlite:///./data/schulmanager.db"
    timezone: str = "Europe/Berlin"

    schulmanager_base_url: str = "https://login.schulmanager-online.de"
    # A Schulmanager login is one HTTP call, far lighter than Pronote's ENT
    # chain, but the service is unofficial: stay as gentle as the Pronote poll.
    schulmanager_sync_interval_seconds: int = 1800

    # Window of homework and timetable to keep in sync, relative to today.
    schulmanager_lookback_days: int = 7
    schulmanager_lookahead_days: int = 30

    @property
    def secrets_dir(self) -> Path:
        """Beside .env, so in the deployment folder: /app/secrets/schulmanager in the container."""
        return ENV_FILE.parent / "secrets" / "schulmanager"


settings = Settings()
