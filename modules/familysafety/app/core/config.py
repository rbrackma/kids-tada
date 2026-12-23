"""Configuration for the Microsoft Family Safety provider module (ADR-0066).

Which account is which child's is chosen in Admin and kept in this module's database
(ADR-0078, app/services/child_links.py), which fills ``settings.children``.

The Microsoft sign-in never touches .env: a parent signs in on Microsoft's own
page (``/admin/login``) and the resulting refresh token lives only in a file on
this module's volume.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import AliasChoices, Field
from pydantic.fields import PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(
    os.environ.get("KIDS_TADA_ENV_FILE") or Path(__file__).resolve().parents[4] / ".env"
)

# How a grant is written (ADR-0066):
#   daily  -- raise today's limit by the reward's minutes, put it back after midnight.
#   window -- unlock Windows from now until now + the reward's minutes ("AllowUntil").
GRANT_METHODS = ("daily", "window")


@dataclass
class FamilySafetyChildConfig:
    id: str  # matches the child's id in the kiosk's database
    member_id: str  # the child's id in the Microsoft family


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # Deliberately NOT named DATABASE_URL -- the module shares the repo's single .env.
    familysafety_database_url: str = "sqlite:///./data/familysafety.db"
    familysafety_module_credentials_file: str = Field(
        default="./data/familysafety-credentials.json",
        validation_alias="FAMILYSAFETY_MODULE_CREDENTIALS_FILE",
    )
    # The household's TIMEZONE; FAMILYSAFETY_TIMEZONE only for whoever set one before (ADR-0078).
    familysafety_timezone: str = Field(
        default="Europe/Paris", validation_alias=AliasChoices("FAMILYSAFETY_TIMEZONE", "TIMEZONE")
    )
    familysafety_grant_method: str = "daily"

    # How often the sign-in is checked (and logged on change), and how often raised
    # days whose midnight has passed are put back.
    familysafety_health_check_seconds: int = 900
    familysafety_restore_check_seconds: int = 900

    _children: list[FamilySafetyChildConfig] = PrivateAttr(default_factory=list)

    def model_post_init(self, context: Any, /) -> None:
        if self.familysafety_grant_method not in GRANT_METHODS:
            raise ValueError(
                f"FAMILYSAFETY_GRANT_METHOD must be one of {', '.join(GRANT_METHODS)} "
                f"(got {self.familysafety_grant_method!r})."
            )

    def set_children(self, children: list[FamilySafetyChildConfig]) -> None:
        self._children = children

    @property
    def secrets_dir(self) -> Path:
        """Beside .env, so in the deployment folder: /app/secrets/familysafety in the container."""
        return ENV_FILE.parent / "secrets" / "familysafety"

    @property
    def children(self) -> list[FamilySafetyChildConfig]:
        return self._children

    def child(self, child_id: str) -> FamilySafetyChildConfig | None:
        return next((c for c in self._children if c.id == child_id), None)


settings = Settings()
