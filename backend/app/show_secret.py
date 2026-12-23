"""Reads back a secret Admin was given, for whoever administers the NAS (ADR-0080).

    python -m app.show_secret           what is kept, and whether it can still be opened
    python -m app.show_secret giphy     its value (or: google)

Run through `scripts/show-secrets.sh`. This is on purpose the only way: no endpoint and no page of
Admin gives a secret back, so nobody on the Wi-Fi can get one. Never import this from the API.
"""

import json
import sys

from app.db.session import SessionLocal
from app.models import GiphyConnection
from app.services.google_token import load_token
from app.services.household import _secrets_folder, google_tokens

UNREADABLE = "can't be opened: its key is missing or is another one. Enter it again in Admin."


def giphy() -> list[tuple[str, str | None]]:
    with SessionLocal() as db:
        row = db.get(GiphyConnection, "global")
        return [] if row is None else [("Giphy key", row.api_key)]


def google() -> list[tuple[str, str | None]]:
    found: list[tuple[str, str | None]] = []
    for name in google_tokens():
        try:
            found.append((f"Google token {name}", json.dumps(load_token(_secrets_folder() / name), indent=2)))
        except Exception:  # noqa: BLE001 - said to the person reading, whatever it is
            found.append((f"Google token {name}", None))
    return found


KINDS = {"giphy": giphy, "google": google}


def main(args: list[str]) -> int:
    if args and args[0] not in KINDS:
        print(f"Unknown: {args[0]}. Known here: {', '.join(KINDS)}")
        return 2
    for kind in args or KINDS:
        found = KINDS[kind]()
        if not found:
            print(f"{kind}: nothing kept")
        for name, value in found:
            state = UNREADABLE if value is None else value if args else "kept, and can be opened"
            print(f"{kind}: {name}: {state}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
