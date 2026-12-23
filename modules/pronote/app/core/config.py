"""Configuration for the Pronote homework-provider module.

Children are declared with indexed ``PRONOTE_CHILD_N_*`` blocks so the module
can serve more than one child. ``PRONOTE_CHILD_N_ID`` must match the kiosk's
own ``CHILD_N_ID``, since that is the key the kiosk correlates homework with.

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
# PRONOTE_CHILD_N_* fields into model_extra when it reads an actual file.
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
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="allow")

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

    _children: list[PronoteChildConfig] = PrivateAttr(default_factory=list)
    _passwords_in_env: set[str] = PrivateAttr(default_factory=set)

    def model_post_init(self, context: Any, /) -> None:
        extra = self.model_extra or {}
        i = 1
        while child_id := extra.get(f"pronote_child_{i}_id"):
            url = extra.get(f"pronote_child_{i}_url")
            username = extra.get(f"pronote_child_{i}_educonnect_username")
            password = extra.get(f"pronote_child_{i}_educonnect_password")
            i += 1
            if password:
                self._passwords_in_env.add(str(child_id))
            if not (url and username and password):
                continue  # a block a parent has emptied, once Admin had the login
            self._children.append(
                PronoteChildConfig(
                    id=str(child_id),
                    name=str(extra.get(f"pronote_child_{i - 1}_name", child_id)),
                    url=str(url),
                    username=str(username),
                    password=str(password),
                    type_user=str(extra.get(f"pronote_child_{i - 1}_type_user", "eleve")),
                )
            )

    @property
    def secrets_dir(self) -> Path:
        """Beside .env, so in the deployment folder: /app/secrets/pronote in the container."""
        return ENV_FILE.parent / "secrets" / "pronote"

    @property
    def children(self) -> list[PronoteChildConfig]:
        return self._children

    @property
    def passwords_in_env(self) -> set[str]:
        """Children whose password is still written in .env, moved or not."""
        return self._passwords_in_env


settings = Settings()
