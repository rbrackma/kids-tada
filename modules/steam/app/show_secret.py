"""Reads back what Admin was given, for whoever administers the NAS (ADR-0080).

    python -m app.show_secret          what is kept, and whether it can still be opened
    python -m app.show_secret --show   the values too

Run through `scripts/show-secrets.sh`. This is on purpose the only way: no endpoint and no page of
Admin gives a secret back, so nobody on the Wi-Fi can get one. Never import this from the API.
Modules share no code: each one has its own.
"""

import sys
from pathlib import Path

from app.core.config import settings
from app.services.secret_file import SecretUnreadable, read_secret

UNREADABLE = "can't be opened: its key is missing or is another one. Sign in to Steam again."


def secrets() -> list[tuple[str, str | None]]:
    found: list[tuple[str, str | None]] = []
    for name, file in (("sign-in", settings.steam_module_credentials_file), ("Family PIN", settings.steam_module_pin_file)):
        try:
            found.append((name, read_secret(Path(file))))
        except FileNotFoundError:
            continue
        except SecretUnreadable:
            found.append((name, None))
    return found


def main(args: list[str]) -> int:
    show = "--show" in args
    found = secrets()
    if not found:
        print("steam: nothing kept")
    for name, value in found:
        state = UNREADABLE if value is None else value if show else "kept, and can be opened"
        print(f"steam: {name}: {state}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
