"""Configuration for the Steam provider module (ADR-0048).

Which account is which child's is chosen in Admin and kept in this module's database
(ADR-0078, app/services/child_links.py), which fills ``settings.children``. The
``STEAM_CHILD_N_*`` blocks of an older .env are only read to take them over once.

The Steam sign-in never touches .env: a parent signs in by scanning a QR
code with the Steam mobile app (``/admin/login``), and the resulting refresh
token lives only in a file on this module's own volume. So does the Family
PIN, if Steam asks for one (``POST /admin/pin``). Unlike Family Link there is
deliberately no ``*_INITIAL_*`` seed from .env.
"""

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import AliasChoices, Field
from pydantic.fields import PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("uvicorn.error")

# Same trick as the kiosk backend and the other modules: pydantic-settings
# only captures the dynamic STEAM_CHILD_N_* keys from an actual .env FILE.
ENV_FILE = Path(
    os.environ.get("KIDS_TADA_ENV_FILE") or Path(__file__).resolve().parents[4] / ".env"
)

# How a grant is written (ADR-0048, spike results):
#   temporary -- Steam's own one-day override, written with SetParentalSettings; Steam expires it
#                at midnight. Verified on a real family: no PIN needed, nothing else changes.
#   weekly    -- fallback, not run against a real family here: raise today's weekly cap (what
#                ha-steam-parental does), restored at midnight by this module.
# (ApprovePlaytime was tried and refused: it only answers a real request from the child.)
GRANT_METHODS = ("temporary", "weekly")
_STEAMID = re.compile(r"^7656\d{13}$")  # 64-bit SteamIDs of individual accounts start with 7656


@dataclass
class SteamChildConfig:
    id: str  # matches the kiosk's CHILD_N_ID
    steamid: str  # the child's 64-bit SteamID (17 digits)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="allow")

    # Deliberately NOT named DATABASE_URL -- the module shares the repo's single .env.
    steam_database_url: str = "sqlite:///./data/steam.db"

    # Where the QR sign-in is saved (refresh token, SteamID), and the Family PIN.
    steam_module_credentials_file: str = Field(
        default="./data/steam-credentials.json", validation_alias="STEAM_MODULE_CREDENTIALS_FILE"
    )
    steam_module_pin_file: str = Field(
        default="./data/steam-pin.txt", validation_alias="STEAM_MODULE_PIN_FILE"
    )

    # The household's TIMEZONE; STEAM_TIMEZONE only for whoever set one before (ADR-0078).
    steam_timezone: str = Field(
        default="Europe/Paris", validation_alias=AliasChoices("STEAM_TIMEZONE", "TIMEZONE")
    )

    steam_grant_method: str = "temporary"

    # How often the sign-in's validity is checked (and logged on change), and how
    # often "weekly" grants whose midnight restore is due are put back.
    steam_health_check_seconds: int = 900
    steam_restore_check_seconds: int = 900
    # How often the day's running-total baseline is saved (ADR-0064): the first save after
    # midnight starts the day, so a short interval keeps the daily figure close to the truth.
    steam_baseline_check_seconds: int = 600

    _children: list[SteamChildConfig] = PrivateAttr(default_factory=list)

    def model_post_init(self, context: Any, /) -> None:
        if self.steam_grant_method not in GRANT_METHODS:
            raise ValueError(
                f"STEAM_GRANT_METHOD must be one of {', '.join(GRANT_METHODS)} "
                f"(got {self.steam_grant_method!r})."
            )
        self._children = self.children_from_env()

    def children_from_env(self) -> list[SteamChildConfig]:
        """The STEAM_CHILD_N_* blocks of an .env written before Admin had this (ADR-0078). Gaps in
        the numbers are fine. A block that isn't right is skipped: Admin is where it is set now,
        and an old line must not keep the module from starting."""
        extra = self.model_extra or {}
        indices = sorted(
            int(match.group(1)) for key in extra if (match := re.fullmatch(r"steam_child_(\d+)_id", key))
        )
        children = []
        for i in indices:
            child_id = str(extra[f"steam_child_{i}_id"])
            account = str(extra.get(f"steam_child_{i}_steamid") or "").strip()
            if not _STEAMID.match(account):
                logger.warning("STEAM_CHILD_%d_STEAMID is not a Steam account id: skipped. "
                               "Link the child in Admin instead.", i)
                continue
            children.append(SteamChildConfig(id=child_id, steamid=account))
        return children

    def set_children(self, children: list[SteamChildConfig]) -> None:
        self._children = children

    @property
    def secrets_dir(self) -> Path:
        """Beside .env, so in the deployment folder: /app/secrets/steam in the container."""
        return ENV_FILE.parent / "secrets" / "steam"

    @property
    def children(self) -> list[SteamChildConfig]:
        return self._children

    def child(self, child_id: str) -> SteamChildConfig | None:
        return next((c for c in self._children if c.id == child_id), None)


settings = Settings()
