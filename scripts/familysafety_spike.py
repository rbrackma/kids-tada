#!/usr/bin/env python3
"""Spike for ADR-0066: does Microsoft Family Safety do what modules/familysafety assumes?
Runbook: docs/spikes/familysafety-spike.md.

Reuses the module's own client, so what is verified here is exactly the code the module runs.
Needs the module's dependencies (modules/familysafety's venv) and a sign-in, made by the parent
on the module's own page (http://localhost:8008/admin/login). This script never asks for one.

    family                The Microsoft family, with a number for each child. Read-only.
    settings [CHILD]      The child's Windows limits, as the module reads them, what is locked or
                          open now, and the time used today. Read-only.
    refresh               Renews the short-lived token now, and checks that Microsoft's new
                          refresh token was saved.
    daily-test [CHILD]    WRITES: today's limit +5 minutes, reads it back, then puts the original
                          back. Refuses to run on a day without a limit.
    window-test [CHILD]   WRITES: opens Windows for 5 minutes. Refuses to run while a parent has
                          locked it or extra time is running. `--close` ends it at once.

CHILD is the number shown by `family` (1, 2, ...). Leave it out with only one child.

Every run is appended, timestamped, to scripts/familysafety_spike.log. First names are shown on
screen only, never logged; tokens are neither shown nor logged.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "modules" / "familysafety"))

from app.services.familysafety_client import (
    DAY_MINUTES,
    DAYS,
    FamilySafetyClient,
    FamilySafetyError,
)

# The same file the locally running module (.claude/launch.json "familysafety") signs in to.
CREDENTIALS = ROOT / "modules" / "familysafety" / "data" / "familysafety-credentials.json"
LOG_FILE = Path(__file__).parent / "familysafety_spike.log"
TZ = ZoneInfo(os.environ.get("FAMILYSAFETY_TIMEZONE", "Europe/Paris"))


def log(line: str) -> None:
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now(UTC).isoformat(timespec='seconds')} {line}\n")


def clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def today_index(now: datetime) -> int:
    return (now.weekday() + 1) % 7  # Microsoft's week starts on Sunday


def children(client: FamilySafetyClient) -> list[dict]:
    return [m for m in client.get_members() if m["supervised"]]


def show_family(client: FamilySafetyClient) -> None:
    found = children(client)
    for n, m in enumerate(found, 1):
        print(f"  child {n}: {m['first_name'] or '(no name)'}  (id for .env: {m['id']})")
    others = [m for m in client.get_members() if not m["supervised"]]
    print(f"  and {len(others)} other member(s), not supervised")
    if not found:
        print("No supervised child: turn on Screen time for the child in Family Safety first.")


def pick_child(client: FamilySafetyClient, number: int | None) -> str:
    found = children(client)
    if number is None and len(found) == 1:
        number = 1
    if number is None or not 1 <= number <= len(found):
        show_family(client)
        sys.exit("Say which child: add its number at the end of the command, for example: settings 1")
    print(f"Child {number}: {found[number - 1]['first_name'] or '(no name)'}")
    return found[number - 1]["id"]


def show_settings(client: FamilySafetyClient, member: str) -> None:
    now = datetime.now(TZ)
    schedule = client.get_schedule(member, now)
    print(f"Limits on: {schedule.enabled}  (applies to {schedule.applies_to}, mode {schedule.mode})")
    for i, day in enumerate(schedule.days):
        limit = "no limit" if day.minutes >= DAY_MINUTES else f"{day.minutes} min"
        hours = ", ".join(f"{clock(a)}-{clock(b)}" for a, b in day.hours) or "never"
        print(f"  {DAYS[i]:>9}: {limit:>9}  hours {hours}{'  <- today' if i == today_index(now) else ''}")
    override = client.get_override(member, now)
    print(f"Now: locked by a parent: {override.locked}; extra time until: {override.allowed_until or '-'}")
    midnight = datetime.combine(now.date(), time.min, TZ)
    print(f"Used today on Windows: {client.get_used_minutes(member, midnight, now)} min")


def refresh(client: FamilySafetyClient) -> None:
    creds = client.credentials()
    before = creds.refresh_token
    creds.expires_at = ""  # forces a renewal on the next call; the refresh token is untouched
    creds.save(CREDENTIALS)
    fresh = FamilySafetyClient(CREDENTIALS)
    fresh.health_check()
    changed = fresh.credentials().refresh_token != before
    print(f"Renewed. Microsoft {'gave a new refresh token, and it is saved' if changed else 'kept the same refresh token'}.")
    print(f"First signed in at {fresh.credentials().signed_in_at}.")


def daily_test(client: FamilySafetyClient, member: str) -> str:
    now = datetime.now(TZ)
    day = today_index(now)
    before = client.get_schedule(member, now)
    original = before.days[day].minutes
    if not before.enabled or original >= DAY_MINUTES - 5:
        print("No limit today -- nothing to raise. Set one in Family Safety first.")
        return "SKIPPED"
    print(f"Before: {original} min")
    try:
        client.set_day(member, before, day, original + 5, now=now)
        print(f"Raised to {original + 5} min, and Microsoft shows it -> WORKS")
        verdict = "WORKS"
        input("Look at the Family Safety app now, then press Enter to put it back... ")
    except (EOFError, KeyboardInterrupt):
        print()
        verdict = "WORKS"
    except FamilySafetyError as exc:
        print(f"-> DID NOT APPLY ({exc})")
        verdict = "DID NOT APPLY"
    # Always: a write that "failed" may still have been applied.
    client.set_day(member, client.get_schedule(member, now), day, original, now=now)
    print(f"Put back to {original} min, and Microsoft shows it.")
    return verdict


def window_test(client: FamilySafetyClient, member: str, close: bool) -> str:
    now = datetime.now(TZ)
    override = client.get_override(member, now)
    if override.locked:
        print("A parent has locked Windows. This test would lift that lock, so it stops here.")
        return "SKIPPED"
    if close:
        client.cancel_override(member, override.target, now)
        print("Extra time ended.")
        return "CLOSED"
    if override.allowed_until:
        print(f"Extra time is already running until {override.allowed_until}: this test would shorten it.")
        return "SKIPPED"
    until = now + timedelta(minutes=5)
    client.allow_until(member, override.target, until, now)
    print(f"Windows open until {until:%H:%M}, and Microsoft shows it -> WORKS. It ends by itself.")
    return "WORKS"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("family")
    sub.add_parser("refresh")
    for name in ("settings", "daily-test", "window-test"):
        p = sub.add_parser(name)
        p.add_argument("child", type=int, nargs="?")
        if name == "window-test":
            p.add_argument("--close", action="store_true")
    args = parser.parse_args()

    if not CREDENTIALS.exists():
        sys.exit("Not signed in yet. Do step 1 of docs/spikes/familysafety-spike.md first.")
    client = FamilySafetyClient(CREDENTIALS)
    result = "ok"
    try:
        if args.cmd == "family":
            show_family(client)
        elif args.cmd == "settings":
            show_settings(client, pick_child(client, args.child))
        elif args.cmd == "refresh":
            refresh(client)
        elif args.cmd == "daily-test":
            result = daily_test(client, pick_child(client, args.child))
        else:
            result = window_test(client, pick_child(client, args.child), args.close)
        log(f"{args.cmd} {result}")
    except FamilySafetyError as exc:
        log(f"{args.cmd} {type(exc).__name__}: {exc}")
        sys.exit(f"!! {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
