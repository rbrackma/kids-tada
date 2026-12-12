#!/usr/bin/env python3
"""Spike for ADR-0048 step 2: does Steam Families' playtime API do what
modules/steam assumes? Runbook: docs/spikes/steam-playtime-spike.md.

Reuses the module's own client, so what is verified here is exactly the code
the module runs. Needs the module's dependencies (modules/steam's venv).

    login                     QR sign-in: writes the QR code to scripts/steam_qr.svg, waits
                              up to 3 min for the parent to approve it in the Steam mobile
                              app, saves the sign-in to scripts/steam_credentials.json.
    family                    The Steam Family: members, roles, SteamIDs. Read-only.
    settings <steamid>        A child's playtime settings, decoded, and the limit the module
                              computes for today. Read-only.
    grant-test <steamid> --method temporary|weekly
                              WRITES, +5 minutes today, then reads back:
                              - temporary: a one-day override that expires by itself
                                15 minutes later;
                              - weekly: raises today's weekly cap, then puts it straight back
                                (refuses to run while a one-day override is active, since
                                that would hide the change and skip the put-back).
                              A Family PIN, if Steam wants one, is read from the file named
                              by STEAM_PIN_FILE (never from the command line).

Every run is appended, timestamped, to scripts/steam_spike.log. Nothing secret is printed.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "modules" / "steam"))

from app.services.steam_client import (
    UNLIMITED_MINUTES,
    QRLoginExpired,
    SteamClient,
    SteamError,
    steam_weekday,
    today_limit,
    with_temporary,
    with_weekly_day,
)

HERE = Path(__file__).parent
# The same file the locally running module (.claude/launch.json "steam") signs in to.
CREDENTIALS = ROOT / "modules" / "steam" / "data" / "steam-credentials.json"
QR_FILE = HERE / "steam_qr.svg"
LOG_FILE = HERE / "steam_spike.log"
TZ = ZoneInfo(os.environ.get("STEAM_TIMEZONE", "Europe/Paris"))
DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def log(line: str) -> None:
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now(UTC).isoformat(timespec='seconds')} {line}\n")


def windows_text(mask: int | None) -> str:
    if mask is None:
        return "-"
    if mask == (1 << 48) - 1:
        return "all day"
    slots = [i for i in range(48) if mask >> i & 1]
    if not slots:
        return "never"
    return f"{slots[0] // 2:02d}:{slots[0] % 2 * 30:02d}-{(slots[-1] + 1) // 2:02d}:{(slots[-1] + 1) % 2 * 30:02d}" + (
        "" if slots == list(range(slots[0], slots[-1] + 1)) else " (with gaps)"
    )


def minutes_text(m: int | None) -> str:
    return "-" if m is None else ("unlimited" if m >= UNLIMITED_MINUTES else f"{m} min")


def show_playtime(client: SteamClient, steamid: str) -> None:
    p = client.get_playtime(steamid)
    now = datetime.now(TZ)
    print(f"Playtime limits on: {p.apply}")
    for i, d in enumerate(p.days):
        mark = "  <- today" if i == steam_weekday(now) else ""
        print(f"  {DAYS[i]}: {minutes_text(d.minutes):>10}  hours {windows_text(d.windows)}{mark}")
    if p.temporary is not None:
        exp = datetime.fromtimestamp(p.temporary_expires or 0, TZ)
        state = "running" if exp > now else "expired"
        print(f"  One-day override: {minutes_text(p.temporary.minutes)}, until {exp:%Y-%m-%d %H:%M} ({state})")
    print(f"Module computes for today: {today_limit(p, now)}")


def login(client: SteamClient) -> None:
    import segno

    challenge = client.begin_qr_login("Kids-TaDa spike")
    segno.make(challenge.url, error="m").save(str(QR_FILE), scale=8, border=2)
    print(f"QR code written to {QR_FILE}")
    print("Scan it with the Steam mobile app of the PARENT account (Steam Guard tab -> scan), then approve.")
    sys.stdout.flush()
    deadline = time.monotonic() + 175
    while time.monotonic() < deadline:
        time.sleep(challenge.interval)
        creds, new = client.poll_qr_login(challenge)
        if new.url != challenge.url:
            segno.make(new.url, error="m").save(str(QR_FILE), scale=8, border=2)
            print(f"Steam rotated the QR code -- {QR_FILE} now holds the new one.")
            sys.stdout.flush()
        challenge = new
        if creds:
            creds.save(CREDENTIALS)
            QR_FILE.unlink(missing_ok=True)
            print(f"Signed in as {creds.account_name or '?'} (SteamID {creds.steamid}); "
                  f"valid until {creds.expires_at:%Y-%m-%d}. Saved to {CREDENTIALS}.")
            return
    raise QRLoginExpired("Not approved within 3 minutes -- run login again.")


def grant_test(client: SteamClient, steamid: str, method: str) -> None:
    pin_file = os.environ.get("STEAM_PIN_FILE")
    pin = Path(pin_file).read_text(encoding="utf-8").strip() if pin_file else None
    now = datetime.now(TZ)
    before = client.get_playtime(steamid)
    base = today_limit(before, now)
    print(f"Before: {base}")
    if base.minutes is None:
        print("No limit today -- nothing to raise. Set one in Steam first.")
        return
    target = base.minutes + 5
    if method == "weekly":
        if base.temporary:
            print("A one-day override is active today -- it would hide a weekly change. "
                  "Run this again once it has expired.")
            return
        index = steam_weekday(now)
        original = before.days[index].minutes
        client.set_settings(steamid, with_weekly_day(before, index, target), pin)
        after = today_limit(client.get_playtime(steamid), now)
        verdict = "WORKS" if after.minutes == target else "DID NOT APPLY"
        print(f"After write: {after}  -> {verdict}")
        if verdict == "WORKS" and original is not None:
            client.set_settings(steamid, with_weekly_day(client.get_playtime(steamid), index, original), pin)
            restored = client.get_playtime(steamid).days[index].minutes
            print(f"Restored today's weekly cap to {restored} min ({'OK' if restored == original else 'MISMATCH!'})")
    else:
        expires = datetime.now(UTC) + timedelta(minutes=15)
        client.set_settings(steamid, with_temporary(before, target, base.windows, expires), pin)
        after = today_limit(client.get_playtime(steamid), now)
        verdict = "WORKS" if after.minutes == target else "DID NOT APPLY"
        print(f"After write: {after}  -> {verdict} (expires {expires.astimezone(TZ):%H:%M})")
    log(f"grant-test {method} {verdict}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login")
    sub.add_parser("family")
    s = sub.add_parser("settings")
    s.add_argument("steamid")
    g = sub.add_parser("grant-test")
    g.add_argument("steamid")
    g.add_argument("--method", choices=("temporary", "weekly"), required=True)
    args = parser.parse_args()

    client = SteamClient(CREDENTIALS)
    try:
        if args.cmd == "login":
            login(client)
        else:
            creds = client.credentials()
            print(f"Signed in as SteamID {creds.steamid}, sign-in valid until {creds.expires_at:%Y-%m-%d}")
            if args.cmd == "family":
                data = client.get_family()
                group = data.get("family_group") or {}
                print(f"Family: {group.get('name')!r} (id {data.get('family_groupid')})")
                for m in group.get("members") or []:
                    print(f"  steamid {m.get('steamid')}  role {m.get('role')}")
            elif args.cmd == "settings":
                show_playtime(client, args.steamid)
            else:
                grant_test(client, args.steamid, args.method)
        log(f"{args.cmd} ok")
    except SteamError as exc:
        log(f"{args.cmd} {type(exc).__name__}: {exc}")
        sys.exit(f"!! {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
