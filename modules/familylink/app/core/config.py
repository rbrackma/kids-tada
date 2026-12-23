"""Configuration for the Family Link provider module (ADR-0046 step 3).

Which account is which child's is chosen in Admin and kept in this module's database
(ADR-0078, app/services/child_links.py), which fills ``settings.children``. The
``FAMILYLINK_CHILD_N_*`` blocks of an older .env are only read to take them over once.

The Google session cookie never comes from .env: it lives only in a file on this
module's own volume, written by a parent pasting a fresh export (ADR-0046). The
first set-up could once take it from ``FAMILYLINK_INITIAL_COOKIE``; that is gone
(ADR-0071).
"""

import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import AliasChoices, Field
from pydantic.fields import PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("uvicorn.error")

# Same trick as the kiosk backend and the Pronote module: pydantic-settings
# only captures values from an actual .env FILE on disk.
ENV_FILE = Path(
    os.environ.get("KIDS_TADA_ENV_FILE") or Path(__file__).resolve().parents[4] / ".env"
)


def _parse_label_map(raw: str) -> dict[str, str]:
    """"Tablette:dev-123,Portable:dev-456" -> {"tablette": "dev-123", "portable": "dev-456"}."""
    result: dict[str, str] = {}
    for pair in str(raw).split(","):
        pair = pair.strip()
        if not pair:
            continue
        label, _, value = pair.partition(":")
        if label and value:
            result[label.strip().lower()] = value.strip()
    return result


@dataclass
class FamilyLinkChildConfig:
    id: str  # matches the kiosk's CHILD_N_ID
    person_id: str  # Family Link's own numeric person id for this child
    # {device label (lowercased) -> Family Link device id}. The label is
    # what a parent typed into ScreenTimeRule.device in Admin (step 1), free
    # text like "Tablette" -- this is the only place that text is resolved
    # to an actual device id.
    devices: dict[str, str] = field(default_factory=dict)
    # Same idea for ScreenTimeRule.app, e.g. "Minecraft" -> the real Android
    # package name Google's API needs, e.g. "com.mojang.minecraftpe".
    apps: dict[str, str] = field(default_factory=dict)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="allow")

    # Deliberately NOT named DATABASE_URL -- see modules/pronote's config.py
    # for why (the module shares the repo's single .env).
    familylink_database_url: str = "sqlite:///./data/familylink.db"

    # Where POST /admin/cookie writes, and where every call reads from.
    # Relative to this module's own working directory / volume -- NOT the
    # same variable as the throw-away spike's FAMILYLINK_COOKIE_FILE, which
    # is a host-relative path for a script run on a parent's own computer
    # (scripts/familylink_write_spike.py); reusing that name here would
    # silently point this module at a path that only makes sense on a host.
    familylink_module_cookie_file: str = Field(
        default="./data/familylink-cookie.txt", validation_alias="FAMILYLINK_MODULE_COOKIE_FILE"
    )

    # The household's TIMEZONE; FAMILYLINK_TIMEZONE only for whoever set one before (ADR-0078).
    familylink_timezone: str = Field(
        default="Europe/Paris", validation_alias=AliasChoices("FAMILYLINK_TIMEZONE", "TIMEZONE")
    )

    # How often to check for app-limit grants whose restore_at has passed.
    # Restores are also attempted once at start-up, so a late check here
    # only matters for a grant made while the module was already running.
    familylink_restore_check_seconds: int = 900
    # How often the module refreshes the Google session the way a browser does (ADR-0052);
    # 0 turns it off. Google's own pages do it about every ten minutes.
    familylink_cookie_rotate_seconds: int = 600
    # How often the module asks Google whether the session still works, and writes it in
    # the session journal (ADR-0052): the lower, the more precisely we know when it died.
    familylink_cookie_check_seconds: int = 300

    _children: list[FamilyLinkChildConfig] = PrivateAttr(default_factory=list)

    def model_post_init(self, context: Any, /) -> None:
        self._children = self.children_from_env()

    def children_from_env(self) -> list[FamilyLinkChildConfig]:
        """The FAMILYLINK_CHILD_N_* blocks of an .env written before Admin had this (ADR-0078). Gaps in
        the numbers are fine. A block that isn't right is skipped: Admin is where it is set now,
        and an old line must not keep the module from starting."""
        extra = self.model_extra or {}
        indices = sorted(
            int(match.group(1)) for key in extra if (match := re.fullmatch(r"familylink_child_(\d+)_id", key))
        )
        children = []
        for i in indices:
            child_id = str(extra[f"familylink_child_{i}_id"])
            account = str(extra.get(f"familylink_child_{i}_person_id") or "").strip()
            if not account:
                logger.warning("FAMILYLINK_CHILD_%d_PERSON_ID is not a Family Link account id: skipped. "
                               "Link the child in Admin instead.", i)
                continue
            children.append(FamilyLinkChildConfig(
                id=child_id, person_id=account,
                devices=_parse_label_map(extra.get(f"familylink_child_{i}_devices", "")),
                apps=_parse_label_map(extra.get(f"familylink_child_{i}_apps", "")),
            ))
        return children

    def set_children(self, children: list[FamilyLinkChildConfig]) -> None:
        self._children = children

    @property
    def secrets_dir(self) -> Path:
        """Beside .env, so in the deployment folder: /app/secrets/familylink in the container."""
        return ENV_FILE.parent / "secrets" / "familylink"

    @property
    def children(self) -> list[FamilyLinkChildConfig]:
        return self._children

    def child(self, child_id: str) -> FamilyLinkChildConfig | None:
        return next((c for c in self._children if c.id == child_id), None)


settings = Settings()
