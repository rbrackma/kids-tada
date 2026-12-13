"""Configuration for the Family Link provider module (ADR-0046 step 3).

Children are declared with indexed ``FAMILYLINK_CHILD_N_*`` blocks, the same
pattern as the Pronote module. ``FAMILYLINK_CHILD_N_ID`` must match the
kiosk's own ``CHILD_N_ID`` -- that is how a ``POST /grant`` naming a kiosk
child id is resolved to the Family Link person id Google's API needs.

The Google session cookie normally never touches .env: ADR-0046's design is
that it lives only in a file on this module's own volume, written by a
parent pasting a fresh export through ``POST /admin/cookie``. There is one
deliberate exception -- ``FAMILYLINK_INITIAL_COOKIE`` -- added for a
smoother *first* setup at the household's own request, and it is a real
security trade-off (a live session cookie sitting in a shared config file,
readable by anything with .env access, instead of only this module's own
volume). It is a **one-time seed only**: used to create the cookie file if
and only if none exists yet, so a later refresh pasted through
``POST /admin/cookie`` is never silently overwritten by a stale .env value
on the next container restart. Flagged in the ADR for a review by the end
of 2026.
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import Field
from pydantic.fields import PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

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

    # One-time seed for the cookie file above, from .env -- see this module's
    # own docstring for the security trade-off and the "review by end of
    # 2026" note. Empty (the default) means: no cookie until one is pasted
    # through POST /admin/cookie, exactly ADR-0046's original design.
    familylink_initial_cookie: str = ""

    familylink_timezone: str = "Europe/Paris"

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
        extra = self.model_extra or {}
        # Scan for every FAMILYLINK_CHILD_N_ID present, rather than counting up
        # from 1 and stopping at the first gap -- a household's children are
        # not guaranteed to have Family Link accounts starting at N=1 (e.g.
        # only CHILD_2 has one), and a gap must not silently hide every child
        # after it.
        indices = sorted(
            int(match.group(1))
            for key in extra
            if (match := re.fullmatch(r"familylink_child_(\d+)_id", key))
        )
        for i in indices:
            child_id = extra[f"familylink_child_{i}_id"]
            person_id = extra.get(f"familylink_child_{i}_person_id")
            if not person_id:
                raise ValueError(
                    f"FAMILYLINK_CHILD_{i}_PERSON_ID is required (child '{child_id}')."
                )
            devices = _parse_label_map(extra.get(f"familylink_child_{i}_devices", ""))
            apps = _parse_label_map(extra.get(f"familylink_child_{i}_apps", ""))
            self._children.append(
                FamilyLinkChildConfig(
                    id=str(child_id), person_id=str(person_id), devices=devices, apps=apps
                )
            )

    @property
    def children(self) -> list[FamilyLinkChildConfig]:
        return self._children

    def child(self, child_id: str) -> FamilyLinkChildConfig | None:
        return next((c for c in self._children if c.id == child_id), None)


settings = Settings()
