#!/usr/bin/env python3
"""One fresh Google sign-in for the Family Link session lab (scripts/familylink_session_lab.py).

    python scripts/familylink_lab_export.py a        # then b, then c

What it does:
1. Starts Edge **itself as a normal program**, not under automation, so Google's sign-in
   block doesn't trigger:
   - with a brand-new, empty profile of its own, so each run is a separate Google session
     that nothing else uses (your everyday Edge is untouched and can stay open);
   - with Edge's device-bound sessions turned off (`--disable-features=…BoundSession…`),
     so the session isn't tied to this PC's security chip (ADR-0052).
2. Opens familylink.google.com. **You sign in by hand**, with the parent account.
3. As soon as the profile holds a signed-in session, it exports every google.com cookie,
   with its domain and path (accounts.google.com's own cookies included), to
   `%USERPROFILE%\\familylink-lab\\<arm>.json`. It prints only the cookie names.
4. Closes that Edge window without signing out, and deletes the profile, so the lab is the
   only holder of the session.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
LAB = Path.home() / "familylink-lab"
ARMS = {"a": 9231, "b": 9232, "c": 9233}
NO_DBSC = "EnableBoundSessionCredentials,EnableStandardBoundSessionCredentials,EnableBoundSessionCredentialsSoftwareKeysForManualTesting"


def main() -> None:
    arm = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
    if arm not in ARMS:
        sys.exit("Usage: python scripts/familylink_lab_export.py a|b|c")
    out = LAB / f"{arm}.json"
    if out.exists():
        sys.exit(f"{out} already exists. Delete it first if you really want a new sign-in for arm {arm}.")
    LAB.mkdir(exist_ok=True)
    port = ARMS[arm]
    profile = Path(tempfile.mkdtemp(prefix=f"familylink-lab-{arm}-"))
    edge = subprocess.Popen([
        str(EDGE), f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
        f"--disable-features={NO_DBSC}", "--no-first-run", "--no-default-browser-check",
        "https://familylink.google.com/"])
    print(f"Edge is open for arm {arm.upper()}. Sign in there with the parent account.")
    print("Waiting for the sign-in (up to 10 minutes)…")
    try:
        with sync_playwright() as p:
            browser = None
            for _ in range(30):
                try:
                    browser = p.chromium.connect_over_cdp(f"http://localhost:{port}")
                    break
                except Exception:  # noqa: BLE001 - Edge is still starting
                    time.sleep(1)
            if browser is None:
                sys.exit("Couldn't reach the Edge window. Close it and run this again.")
            context = browser.contexts[0]
            deadline = time.time() + 600
            cookies: list[dict] = []
            while time.time() < deadline:
                cookies = [c for c in context.cookies() if c["domain"].lstrip(".").endswith("google.com")]
                names = {c["name"] for c in cookies}
                if {"SAPISID", "__Secure-1PSIDTS"} <= names:
                    time.sleep(8)  # let the sign-in finish setting its last cookies
                    cookies = [c for c in context.cookies() if c["domain"].lstrip(".").endswith("google.com")]
                    break
                time.sleep(3)
            else:
                sys.exit("No sign-in within 10 minutes. Run this again when you're ready.")
            rows = [{"name": c["name"], "value": c["value"], "domain": c["domain"], "path": c["path"],
                     "secure": c["secure"], "hostOnly": not c["domain"].startswith("."),
                     "expirationDate": c["expires"] if c["expires"] and c["expires"] > 0 else None}
                    for c in cookies]
            out.write_text(json.dumps(rows), encoding="utf-8")
            by_domain: dict[str, list[str]] = {}
            for c in cookies:
                by_domain.setdefault(c["domain"], []).append(c["name"])
            print(f"\nSaved {len(rows)} cookies to {out} (names only below):")
            for domain, names in sorted(by_domain.items()):
                print(f"  {domain}: {', '.join(sorted(names))}")
            bound = any(c["name"].endswith("PSIDRTS") for c in cookies)
            print("\nDevice-bound session:", "YES (has PSIDRTS)" if bound else "no")
            browser.close()
    finally:
        edge.terminate()
        try:
            edge.wait(10)
        except subprocess.TimeoutExpired:
            edge.kill()
        time.sleep(2)
        shutil.rmtree(profile, ignore_errors=True)
    print(f"\nDone. Edge for arm {arm.upper()} is closed (not signed out). Tell Claude, or run the next arm.")


if __name__ == "__main__":
    main()
