#!/usr/bin/env python3
"""One fresh Google sign-in from **Firefox** for the Family Link session lab.

    python scripts/familylink_lab_export_firefox.py d        # then e

Why Firefox: Edge and Chrome tie a Google session to the PC's security chip (device-bound
sessions, the `__Secure-1PSIDRTS` cookie). A cookie copied out of them can't prove it holds
that key, so Google ends it about 2 hours after sign-in however it's refreshed (the Edge arms
A, B and C of 2026-12-20 all died at 130 min). Firefox doesn't bind sessions to the device.

What it does:
1. Starts the installed Firefox **as a normal program**, with a brand-new, empty profile of its
   own (`-profile … -no-remote`), so each run is a separate Google session that nothing else
   uses. Your everyday Firefox is untouched.
2. Opens familylink.google.com. **You sign in by hand**, with the parent account.
3. Reads the profile's `cookies.sqlite` (a copy, with its write-ahead log) until a signed-in
   session is there, then exports every google.com cookie with its domain and path to
   `%USERPROFILE%\\familylink-lab\\<arm>.json`. It prints only the cookie names.
4. Closes that Firefox without signing out, and deletes the profile, so the lab is the only
   holder of the session.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FIREFOX = Path(r"C:\Program Files\Mozilla Firefox\firefox.exe")
LAB = Path.home() / "familylink-lab"
ARMS = {"d": "control", "e": "jar"}
SIGNED_IN = {"SAPISID", "__Secure-1PSID", "__Host-1PLSID"}


def read_cookies(profile: Path) -> list[dict]:
    """Every google.com cookie in the profile, from a copy (Firefox keeps the file open)."""
    db = profile / "cookies.sqlite"
    if not db.exists():
        return []
    copy = Path(tempfile.mkdtemp(prefix="ff-cookies-"))
    try:
        for suffix in ("", "-wal", "-shm"):
            src = profile / f"cookies.sqlite{suffix}"
            if src.exists():
                shutil.copy2(src, copy / f"cookies.sqlite{suffix}")
        con = sqlite3.connect(copy / "cookies.sqlite")
        try:
            rows = con.execute(
                "SELECT name, value, host, path, isSecure, expiry FROM moz_cookies").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []  # caught mid-write: try again on the next round
    finally:
        shutil.rmtree(copy, ignore_errors=True)
    cookies = []
    for name, value, host, path, secure, expiry in rows:
        if not host.lstrip(".").endswith("google.com"):
            continue
        # Firefox stores expiry in seconds, or milliseconds in newer versions.
        expires = expiry / 1000 if expiry and expiry > 10**11 else expiry
        cookies.append({"name": name, "value": value, "domain": host, "path": path,
                        "secure": bool(secure), "hostOnly": not host.startswith("."),
                        "expirationDate": expires or None})
    return cookies


def close_profile_firefox(profile: Path) -> None:
    """Ends every Firefox running on this profile. Firefox may restart itself while it sets up
    a new profile, so the process this script started isn't always the window you see."""
    needle = str(profile).replace("'", "''")
    command = (
        "Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | "
        f"Where-Object {{ $_.CommandLine -like '*{needle}*' }} | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", command], check=False, capture_output=True)


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)  # progress shows even when piped
    arm = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
    if arm not in ARMS:
        sys.exit("Usage: python scripts/familylink_lab_export_firefox.py d|e")
    if not FIREFOX.exists():
        sys.exit(f"Firefox isn't at {FIREFOX}.")
    out = LAB / f"{arm}.json"
    if out.exists():
        sys.exit(f"{out} already exists. Delete it first if you really want a new sign-in for arm {arm}.")
    LAB.mkdir(exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix=f"familylink-lab-{arm}-"))
    firefox = subprocess.Popen([str(FIREFOX), "-profile", str(profile), "-no-remote",
                                "https://familylink.google.com/"])
    print(f"Firefox is open for arm {arm.upper()} ({ARMS[arm]}). Sign in there with the parent account.")
    print("Waiting for the sign-in (up to 10 minutes)…")
    try:
        deadline = time.time() + 600
        cookies: list[dict] = []
        while time.time() < deadline:
            cookies = read_cookies(profile)
            # Firefox never gets __Secure-1PSIDTS (Google gives that short-lived cookie to
            # Chromium browsers only): the sign-in is done once the account's own cookies are.
            if SIGNED_IN <= {c["name"] for c in cookies}:
                time.sleep(10)  # let the sign-in finish setting its last cookies
                cookies = read_cookies(profile)
                break
            time.sleep(3)
        else:
            sys.exit("No sign-in within 10 minutes. Run this again when you're ready.")
        out.write_text(json.dumps(cookies), encoding="utf-8")
        by_domain: dict[str, list[str]] = {}
        for c in cookies:
            by_domain.setdefault(c["domain"], []).append(c["name"])
        print(f"\nSaved {len(cookies)} cookies to {out} (names only below):")
        for domain, names in sorted(by_domain.items()):
            print(f"  {domain}: {', '.join(sorted(names))}")
        bound = any(c["name"].endswith("PSIDRTS") for c in cookies)
        print("\nDevice-bound session:", "YES (has PSIDRTS)" if bound else "no")
    finally:
        firefox.terminate()
        try:
            firefox.wait(10)
        except subprocess.TimeoutExpired:
            firefox.kill()
        close_profile_firefox(profile)
        time.sleep(2)
        shutil.rmtree(profile, ignore_errors=True)
    print(f"\nDone. Firefox for arm {arm.upper()} is closed (not signed out). Tell Claude, or run the next arm.")


if __name__ == "__main__":
    main()
