"""Configuration for the Microsoft Family Safety provider module (ADR-0066).

Children are declared with indexed ``FAMILYSAFETY_CHILD_N_*`` blocks, the same
pattern as the Steam module. ``FAMILYSAFETY_CHILD_N_ID`` must match the kiosk's
own ``CHILD_N_ID``; ``FAMILYSAFETY_CHILD_N_MEMBER_ID`` is the child's id in the
Microsoft family, listed by ``GET /admin/family`` once a parent has signed in.

The Microsoft sign-in never touches .env: a parent signs in on Microsoft's own
page (``/admin/login``) and the resulting refresh token lives only in a file on
this module's volume.
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import Field
from pydantic.fields import PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Same trick as the other modules: pydantic-settings only captures the dynamic
# FAMILYSAFETY_CHILD_N_* keys from an actual .env FILE.
ENV_FILE = Path(
    os.environ.get("KIDS_TADA_ENV_FILE") or Path(__file__).resolve().parents[4] / ".env"
)

# How a grant is written (ADR-0066):
#   daily  -- raise today's limit by the reward's minutes, put it back after midnight.
#   window -- unlock Windows from now until now + the reward's minutes ("AllowUntil").
GRANT_METHODS = ("daily", "window")


@dataclass
class FamilySafetyChildConfig:
    id: str  # matches the kiosk's CHILD_N_ID
    member_id: str  # the child's id in the Microsoft family


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="allow")

    # Deliberately NOT named DATABASE_URL -- the module shares the repo's single .env.
    familysafety_database_url: str = "sqlite:///./data/familysafety.db"
    familysafety_module_credentials_file: str = Field(
        default="./data/familysafety-credentials.json",
        validation_alias="FAMILYSAFETY_MODULE_CREDENTIALS_FILE",
    )
    familysafety_timezone: str = "Europe/Paris"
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
        extra = self.model_extra or {}
        # Every FAMILYSAFETY_CHILD_N_ID present, gaps allowed.
        indices = sorted(
            int(match.group(1))
            for key in extra
            if (match := re.fullmatch(r"familysafety_child_(\d+)_id", key))
        )
        for i in indices:
            child_id = str(extra[f"familysafety_child_{i}_id"])
            member_id = str(extra.get(f"familysafety_child_{i}_member_id") or "").strip()
            if not member_id:
                raise ValueError(f"FAMILYSAFETY_CHILD_{i}_MEMBER_ID is required (child '{child_id}').")
            # It goes into a URL path; Microsoft's ids are letters, digits and dashes.
            if not re.fullmatch(r"[A-Za-z0-9-]+", member_id):
                raise ValueError(
                    f"FAMILYSAFETY_CHILD_{i}_MEMBER_ID must be the id GET /admin/family shows "
                    f"(child '{child_id}') -- not an email address or a name."
                )
            self._children.append(FamilySafetyChildConfig(id=child_id, member_id=member_id))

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
