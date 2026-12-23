"""The household as set up in Admin: its children, its coins, its school module (ADR-0078).

These used to be lines in .env. Now they are rows, and `settings` stays the one place the rest
of the code reads them from: `start` and every change copy the rows into it. An .env that still
has the old lines is taken over once; after that Admin decides and the lines do nothing.
"""

import json
import logging
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import ChildConfig, settings
from app.models import HiddenFromMainScreen, HouseholdChild, HouseholdSettings, TaskSourceSettings

logger = logging.getLogger("uvicorn.error")

_SETTINGS_ID = "global"
# Each number a parent can change, with its lowest and highest value.
NUMBERS: dict[str, tuple[int, int]] = {
    "default_coin_value": (0, 100),
    "homework_coin_value": (0, 100),
    "grade_coin_value": (0, 100),
    "document_filing_coins": (0, 100),
    "homework_base_horizon_days": (1, 14),
    "homework_max_extra_days": (0, 14),
}
# The two school modules, at the addresses compose.yml gives them.
SCHOOLS = {
    "pronote": "http://kids-tada-school-pronote:8001",
    "schulmanager": "http://kids-tada-school-schulmanager:8006",
}
# What starts a module (COMPOSE_PROFILES) is also what connects it: no second switch.
_ADDRESSES = {
    "documents_provider_url": ("classify", "http://kids-tada-scanner-classifier:8002"),
    "familylink_provider_url": ("familylink", "http://kids-tada-familylink:8004"),
    "steam_provider_url": ("steam", "http://kids-tada-steam:8005"),
    "familysafety_provider_url": ("familysafety", "http://kids-tada-familysafety:8008"),
}


class NotAGoogleToken(ValueError):
    """`code` says why, for Admin: `not_a_token`, `credentials_file` (the Google app's file, which looks
    alike), or what `connection_state` answers when Google won't take it."""

    def __init__(self, code: str = "not_a_token") -> None:
        super().__init__(code)
        self.code = code


def profiles() -> set[str] | None:
    """The compose profiles switched on, or None when that is not known (local development)."""
    raw = os.environ.get("COMPOSE_PROFILES")
    return None if raw is None else {p.strip() for p in raw.split(",") if p.strip()}


def _connect_modules() -> None:
    on = profiles()
    for name, (profile, address) in _ADDRESSES.items():
        if on is not None:
            setattr(settings, name, address if profile in on else "")
        elif not getattr(settings, name).startswith("http"):
            setattr(settings, name, "")  # an old switch like `FAMILYLINK_PROVIDER_URL=on`


def _uses_compose_school() -> bool:
    """False for a school module at an address of its own (development, another provider)."""
    return settings.homework_provider_url in SCHOOLS.values()


def _first_school() -> str:
    if settings.homework_provider_url == SCHOOLS["schulmanager"]:
        return "schulmanager"
    # Its profile switched on without the old second switch: nobody starts it for nothing.
    if "SCHOOL_MODULE_URL" not in os.environ and "schulmanager" in (profiles() or ()):
        return "schulmanager"
    return "pronote"


def start(db: Session) -> None:
    """Once, when the backend starts."""
    _connect_modules()
    for child in settings.children_from_env():
        if db.get(HouseholdChild, child.id) is None:
            db.add(HouseholdChild(
                id=child.id, name=child.name, color=child.color, coin_pool=child.coin_pool,
                task_list_prefix=child.task_list_prefix, google_file=child.token_file,
                position=_next_position(db),
            ))
            db.flush()
    if db.get(HouseholdSettings, _SETTINGS_ID) is None:
        db.add(HouseholdSettings(
            id=_SETTINGS_ID, school_module=_first_school(),
            **{name: min(max(getattr(settings, name), low), high) for name, (low, high) in NUMBERS.items()},
        ))
    db.commit()
    apply(db)


def apply(db: Session) -> None:
    settings.set_children([
        ChildConfig(
            id=c.id, name=c.name, color=c.color, coin_pool=c.coin_pool,
            task_list_prefix=c.task_list_prefix, token_file=c.google_file,
        )
        for c in children(db)
    ])
    row = db.get(HouseholdSettings, _SETTINGS_ID)
    if row is not None:
        for name in NUMBERS:
            setattr(settings, name, getattr(row, name))
        if _uses_compose_school():
            settings.homework_provider_url = SCHOOLS[row.school_module]

    from app.api.setup import clear_cache
    from app.services import task_provider

    task_provider.show_demo(settings.demo_active)
    clear_cache()


# --- Children -----------------------------------------------------------------------------


def _next_position(db: Session) -> int:
    last = db.query(HouseholdChild).order_by(HouseholdChild.position.desc()).first()
    return last.position + 1 if last else 1


def children(db: Session) -> list[HouseholdChild]:
    return (
        db.query(HouseholdChild).filter(HouseholdChild.removed_at.is_(None))
        .order_by(HouseholdChild.position).all()
    )


def removed_children(db: Session) -> list[HouseholdChild]:
    return (
        db.query(HouseholdChild).filter(HouseholdChild.removed_at.isnot(None))
        .order_by(HouseholdChild.removed_at.desc()).all()
    )


def add_child(db: Session, **values) -> HouseholdChild:
    """The id is never used twice, so a new child can't inherit a removed one's coins."""
    taken = {row.id for row in db.query(HouseholdChild)}
    n = 1
    while f"child{n}" in taken:
        n += 1
    child = HouseholdChild(id=f"child{n}", position=_next_position(db), **values)
    db.add(child)
    if child.google_file:  # Google Tasks was picked in the form, whatever the household once chose
        db.add(TaskSourceSettings(id=child.id, source="google"))
    db.commit()
    apply(db)
    return child


def update_child(db: Session, child: HouseholdChild, **values) -> None:
    for name, value in values.items():
        setattr(child, name, value)
    db.commit()
    apply(db)


def same_name(typed: str, name: str) -> bool:
    """Capitals don't count: a phone puts one by itself."""
    return typed.strip().casefold() == name.strip().casefold()


def remove_child(db: Session, child: HouseholdChild) -> None:
    update_child(db, child, removed_at=datetime.now(UTC).replace(tzinfo=None))


def restore_child(db: Session, child: HouseholdChild) -> None:
    update_child(db, child, removed_at=None, position=_next_position(db))


def hidden_from_main_screen(db: Session) -> set[str]:
    return {row.child_id for row in db.query(HiddenFromMainScreen)}


def set_on_main_screen(db: Session, child_id: str, shown: bool) -> None:
    """Everything the child has stays. Only a mission nobody can see any more is called off:
    left running, it would end by taking coins."""
    from app.services.countdowns import call_off_unseen_countdowns

    row = db.get(HiddenFromMainScreen, child_id)
    if shown and row is not None:
        db.delete(row)
    elif not shown and row is None:
        db.add(HiddenFromMainScreen(child_id=child_id))
    db.commit()
    if not shown:
        call_off_unseen_countdowns(db, child_id, hidden_from_main_screen(db))


# --- Coins, homework, school ---------------------------------------------------------------


def values(db: Session) -> dict:
    row = db.get(HouseholdSettings, _SETTINGS_ID)
    school = row.school_module if row is not None and _uses_compose_school() else None
    return {**{name: getattr(settings, name) for name in NUMBERS}, "school_module": school,
            "timezone": settings.timezone}


def update_values(db: Session, changes: dict) -> None:
    row = db.get(HouseholdSettings, _SETTINGS_ID)
    if row is None:
        start(db)
        row = db.get(HouseholdSettings, _SETTINGS_ID)
    for name, value in changes.items():
        setattr(row, name, value)
    db.commit()
    apply(db)


# --- Google's token files ------------------------------------------------------------------


def _secrets_folder() -> Path:
    here = Path(settings.secrets_dir)
    beside = Path("..") / here
    return beside if not here.is_dir() and beside.is_dir() else here


def google_tokens() -> list[str]:
    """File names only. The encryption key and the credentials file are not tokens."""
    folder = _secrets_folder()
    return sorted(p.name for p in folder.glob("*token*.json")) if folder.is_dir() else []


def save_google_token(content: str) -> str:
    """Keeps a token made on a computer (get-started.md), encrypted, and returns its file name.
    Google is asked first: one that doesn't work is not kept.
    A token for the same Google project and account replaces nothing by itself: the name is new."""
    from app.services.google_token import load_token
    from app.services.gtasks_sync import connection_state

    try:
        token = json.loads(content)
    except ValueError as exc:
        raise NotAGoogleToken from exc
    if isinstance(token, dict) and ("installed" in token or "web" in token):
        raise NotAGoogleToken("credentials_file")
    if not isinstance(token, dict) or not all(
        isinstance(token.get(key), str) and token[key] for key in ("refresh_token", "client_id", "client_secret")
    ):
        raise NotAGoogleToken
    folder = _secrets_folder()
    folder.mkdir(parents=True, exist_ok=True)
    numbers = [int(m.group(1)) for n in google_tokens() if (m := re.search(r"account(\d+)\.json$", n))]
    path = folder / f"google-api-token-account{max(numbers, default=0) + 1}.json"
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".token-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(token, f)
    os.replace(tmp, path)
    load_token(path)  # encrypts it where it is
    state = connection_state(path.name)
    if state != "ok":
        path.unlink(missing_ok=True)
        raise NotAGoogleToken(state)
    return path.name
