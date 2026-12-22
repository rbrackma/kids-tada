import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic.fields import PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

# pydantic-settings only captures undeclared CHILD_N_* fields into model_extra when it
# reads an actual .env FILE — real process env vars alone (e.g. Docker Compose's
# `env_file:` directive, which never puts a physical file on disk) are not enough.
# Local dev: repo root, two levels above backend/. Containers: KIDS_TADA_ENV_FILE
# is set explicitly (see backend/Dockerfile) to wherever the bind-mounted .env lands.
ENV_FILE = Path(
    os.environ.get("KIDS_TADA_ENV_FILE")
    or Path(__file__).resolve().parents[3] / ".env"
)


@dataclass
class ChildConfig:
    id: str
    name: str
    task_list_prefix: str
    color: str
    credentials_file: str
    token_file: str
    coin_pool: bool = False  # resolved at load time from CHILD_N_COIN_POOL or COIN_MODE (ADR-0013)
    giphy_keywords: list[str] = field(default_factory=list)  # CHILD_N_GIPHY_KEYWORDS, space-separated
    # The sample child DEMO_MODE adds while no real child is configured (ADR-0056). Its tasks
    # come from the built-in DemoTaskProvider, never from Google.
    is_demo: bool = False


# The demo child (ADR-0056). A fixed id, so the coins and ticks it collects in the database
# stay its own and never land on a real child configured later.
DEMO_CHILD_ID = "demo"
DEMO_CHILD_NAME = "John"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, env_file_encoding="utf-8", extra="allow"
    )

    database_url: str = "sqlite:///./kids-tasks.db"
    timezone: str = "Europe/Paris"

    default_coin_value: int = 1
    screen_sleep_after_seconds: int = 60

    # Family-wide default for whether children's coins pool together (ADR-0013).
    # Any child can override this individually via CHILD_N_COIN_POOL.
    coin_mode: Literal["individual", "shared"] = "individual"

    # Homework provider module (ADR-0022). Base URL of the container that
    # serves the provider contract — Pronote here, but the backend only ever
    # speaks the contract, never anything country-specific. Empty disables the
    # whole homework feature, so a household without one sees no change.
    homework_provider_url: str = ""

    # Document classification module (ADR-0032). Base URL of the classify container,
    # which proposes a subject for each scanned document; the kiosk shows the proposal
    # to the child, and accepting it files the document. Empty disables the feature
    # entirely, so a household without a scanner sees no change.
    documents_provider_url: str = ""
    # Coins a child earns for filing a scanned document under a school course (ADR-0041),
    # once per document. Nothing for other folders, for deleting, or for anything a parent
    # does in Admin. 0 turns it off.
    document_filing_coins: int = 1

    # What homework is on screen, and when (ADR-0023).
    #
    # The floor of the always-visible window: 1 = "everything due up to and
    # including tomorrow". It is a floor, not the whole rule — when nothing is
    # due inside it, the window stretches to the next day that does have
    # homework, so asking on a Friday still shows Monday's work.
    homework_base_horizon_days: int = 1
    # How many days *past* that window a child may reveal for themselves.
    homework_max_extra_days: int = 7

    homework_coin_value: int = 1
    # The incentive to work ahead: extra coins for completing homework due
    # beyond the base horizon. 0 turns the incentive off without disabling
    # the reveal-more control itself.
    homework_ahead_bonus_coins: int = 1

    # Grades on the kiosk (ADR-0028). Reuses `homework_provider_url` — same
    # module, no separate URL to configure. What counts as "good enough to
    # show and pay a coin for" is admin-editable at runtime (GradeSettings),
    # so unlike the homework coin value this has no per-item bonus concept.
    grade_coin_value: int = 1

    # Family Link automatic-grant module (ADR-0046 step 3). Base URL of the
    # kids-tada-familylink container. Empty disables automatic granting
    # entirely: a claimed reward then behaves exactly as it did in step 1,
    # landing in Admin's manual "to grant" list. Unlike homework's
    # provider call, a claim is never blocked by this being unreachable or
    # rejecting the grant — the reward is already claimed either way, and
    # only whether it was *also* auto-granted differs (ADR-0046: "the child
    # is never denied a reward because Google changed something").
    familylink_provider_url: str = ""

    # Steam automatic-grant module (ADR-0048), base URL of kids-tada-steam. Same
    # switch and same guarantees as familylink_provider_url just above.
    steam_provider_url: str = ""

    # Microsoft Family Safety automatic-grant module (ADR-0066), base URL of
    # kids-tada-familysafety. Same switch and same guarantees as the two above.
    familysafety_provider_url: str = ""
    # How often the backend writes down each container's memory and the NAS's available memory
    # (ADR-0054). 0 switches it off. Measure only — nothing alerts on it yet.
    memory_sample_seconds: int = 600

    # First-run onboarding (ADR-0056). DEMO_MODE=true shows a sample child, John, with a few
    # built-in tasks, as long as no CHILD_N_* block is configured: a household sees the kiosk
    # working before setting up Google. Once a real child exists it has no effect at all.
    demo_mode: bool = False
    # Where the Google credential and token files live (compose mounts ./secrets here). A
    # CHILD_N_*_FILE that isn't found as written is also looked for in this folder, so a plain
    # file name in .env works wherever the file sits (see resolve_secret_file).
    secrets_dir: str = "secrets"

    # Celebration GIF daily download (see backend/app/services/gifs.py).
    giphy_api_key: str = ""
    giphy_max_downloads_a_day: int = 30  # split evenly across children with CHILD_N_GIPHY_KEYWORDS set
    giphy_max_kept_on_disk: int = 300  # daily download pauses once this many are approved

    _children: list[ChildConfig] = PrivateAttr(default_factory=list)

    def model_post_init(self, context: Any, /) -> None:
        extra = self.model_extra or {}
        i = 1
        while child_id := extra.get(f"child_{i}_id"):
            # Both optional since built-in lists (ADR-0063): a household without Google sets
            # neither. With Google, there is still no shared default: each child names its own.
            credentials_file = extra.get(f"child_{i}_credentials_file") or ""
            token_file = extra.get(f"child_{i}_token_file") or ""
            coin_pool_override = extra.get(f"child_{i}_coin_pool", self.coin_mode)
            giphy_keywords = str(extra.get(f"child_{i}_giphy_keywords", "")).split()
            self._children.append(ChildConfig(
                id=child_id,
                name=extra.get(f"child_{i}_name", child_id),
                task_list_prefix=extra.get(f"child_{i}_task_list_prefix", ""),
                color=extra.get(f"child_{i}_color", "#888888"),
                credentials_file=credentials_file,
                token_file=token_file,
                coin_pool=str(coin_pool_override).strip().lower() == "shared",
                giphy_keywords=giphy_keywords,
            ))
            i += 1
        if not self._children and self.demo_mode:
            self._children.append(ChildConfig(
                id=DEMO_CHILD_ID, name=DEMO_CHILD_NAME, task_list_prefix=DEMO_CHILD_NAME,
                color="#f6bf26", credentials_file="", token_file="", is_demo=True,
            ))

    @property
    def demo_active(self) -> bool:
        """True when the only child on screen is the DEMO_MODE sample child."""
        return any(c.is_demo for c in self._children)

    @property
    def children(self) -> list[ChildConfig]:
        return self._children


settings = Settings()


def resolve_secret_file(name: str) -> Path | None:
    """Where a CHILD_N_CREDENTIALS_FILE / CHILD_N_TOKEN_FILE actually is, or None.

    Looked for as written (relative to the working directory), then in its parent (a backend
    started from backend/ in local development), then by file name in SECRETS_DIR and its
    parent's — the ./secrets folder compose mounts (ADR-0056). The last two are what keep an
    older .env with a bare `google-api-token-account1.json` working once the files move there.
    """
    if not name:
        return None
    given = Path(name)
    secrets = Path(settings.secrets_dir)
    for candidate in (given, Path("..") / given, secrets / given.name, Path("..") / secrets / given.name):
        if candidate.is_file():
            return candidate
    return None
