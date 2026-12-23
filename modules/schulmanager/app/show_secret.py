"""Reads back what Admin was given, for whoever administers the NAS (ADR-0080).

    python -m app.show_secret          what is kept, and whether it can still be opened
    python -m app.show_secret --show   the values too

Run through `scripts/show-secrets.sh`. This is on purpose the only way: no endpoint and no page of
Admin gives a secret back, so nobody on the Wi-Fi can get one. Never import this from the API.
Modules share no code: each one has its own.
"""

import sys

from app.db.session import SessionLocal
from app.models import SchoolLogin

UNREADABLE = "can't be opened: its key is missing or is another one. Enter it again in Admin."


def secrets() -> list[tuple[str, str | None]]:
    """Each child by id, as everywhere in this module."""
    with SessionLocal() as db:
        logins = db.query(SchoolLogin).filter(SchoolLogin.connected).order_by(SchoolLogin.child_id).all()
        return [
            (f"{login.child_id} {part}", value)
            for login in logins
            for part, value in (("email", login.email), ("password", login.password))
        ]


def main(args: list[str]) -> int:
    show = "--show" in args
    found = secrets()
    if not found:
        print("schulmanager: nothing kept")
    for name, value in found:
        state = UNREADABLE if value is None else value if show else "kept, and can be opened"
        print(f"schulmanager: {name}: {state}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
