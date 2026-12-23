"""Configuration for the Schulmanager Online homework-provider module.

Children are declared with indexed ``SCHULMANAGER_CHILD_N_*`` blocks, the same
pattern as the Pronote module. ``SCHULMANAGER_CHILD_N_ID`` must match the
kiosk's own ``CHILD_N_ID``, since that is the key the kiosk correlates homework
with.

A parent account in Schulmanager sees every child it is linked to, so several
children usually share one login: give each block the same email and password
and tell them apart with ``SCHULMANAGER_CHILD_N_STUDENT`` (the child's first
name as Schulmanager spells it, or its numeric student id). The module logs in
once per distinct account, not once per child.

**Logins no longer belong in .env.** A parent enters them in Admin, and the module keeps them
encrypted (ADR-0071). A block still found here is moved there once, at start, by
``app/services/logins.py``.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic.fields import PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Same trick as the kiosk backend: pydantic-settings only captures undeclared
# SCHULMANAGER_CHILD_N_* fields into model_extra when it reads an actual file.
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
    # answers with a list of accounts instead of logging in).
    institution_id: int | None = None
    grade_scale: str = "noten"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="allow")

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

    _children: list[SchulmanagerChildConfig] = PrivateAttr(default_factory=list)
    _passwords_in_env: set[str] = PrivateAttr(default_factory=set)

    def model_post_init(self, context: Any, /) -> None:
        extra = self.model_extra or {}
        i = 1
        while child_id := extra.get(f"schulmanager_child_{i}_id"):
            email = extra.get(f"schulmanager_child_{i}_email")
            password = extra.get(f"schulmanager_child_{i}_password")
            if password:
                self._passwords_in_env.add(str(child_id))
            if not (email and password):
                i += 1
                continue  # a block a parent has emptied, once Admin had the login
            scale = str(extra.get(f"schulmanager_child_{i}_grade_scale") or "noten").lower()
            if scale not in GRADE_SCALES:
                raise ValueError(
                    f"SCHULMANAGER_CHILD_{i}_GRADE_SCALE must be one of {', '.join(GRADE_SCALES)} "
                    f"(child '{child_id}')."
                )
            institution = extra.get(f"schulmanager_child_{i}_institution_id")
            self._children.append(
                SchulmanagerChildConfig(
                    id=str(child_id),
                    name=str(extra.get(f"schulmanager_child_{i}_name", child_id)),
                    email=str(email),
                    password=str(password),
                    student=str(extra.get(f"schulmanager_child_{i}_student") or ""),
                    institution_id=int(institution) if institution else None,
                    grade_scale=scale,
                )
            )
            i += 1

    @property
    def secrets_dir(self) -> Path:
        """Beside .env, so in the deployment folder: /app/secrets/schulmanager in the container."""
        return ENV_FILE.parent / "secrets" / "schulmanager"

    @property
    def children(self) -> list[SchulmanagerChildConfig]:
        return self._children

    @property
    def passwords_in_env(self) -> set[str]:
        """Children whose password is still written in .env, moved or not."""
        return self._passwords_in_env


settings = Settings()
