#!/usr/bin/env python3
"""Export google.com cookies from an already-logged-in Edge session, attached
over the Chrome DevTools Protocol -- for scripts/familylink_write_spike.py
and scripts/familylink_list.py.

Why this exists: copying cookies by eye from DevTools (Network tab, or the
Application > Cookies table) turned out to be unreliable -- easy to miss one,
or to grab a regional-TLD domain's value (.google.fr) instead of the real
.google.com one. This reads them straight from the live browser instead.

Needs the `playwright` package and a Chromium/Chrome/Edge browser binary
installed for it (`pip install playwright && playwright install chromium`),
unlike the other scripts/familylink_*.py scripts, which need nothing extra.

Setup (see docs/spikes/familylink-write-spike.md step 0 for the full how-to):
    1. Fully close every Edge window first (a flag on a new window is
       silently ignored if Edge is already running).
    2. Start Edge yourself, normally -- this script never launches or drives
       the browser, only attaches to it afterwards, so Google's automated-
       sign-in block never triggers:
           & "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe" `
               --remote-debugging-port=9222 --user-data-dir="$env:TEMP\\edge-familylink-debug"
    3. Sign in to https://familylink.google.com there, by hand.

Run:
    python3 scripts/export_live_cookies.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT_PATH = Path(__file__).with_name("live_cookies.txt")


def fail(message: str) -> None:
    """Print the problem, then the setup steps from this file's own docstring --
    so whoever hit the problem sees exactly what to do next, right here, instead
    of having to go open this file and read it."""
    print(f"\n!! {message}\n", file=sys.stderr)
    print(__doc__, file=sys.stderr)
    sys.exit(1)


with sync_playwright() as p:
    try:
        browser = p.chromium.connect_over_cdp("http://localhost:9222")
    except Exception as exc:  # noqa: BLE001 - any connection failure gets the same guidance
        fail(
            "Could not connect to Edge on port 9222. Is it running with "
            f"--remote-debugging-port=9222? ({exc})"
        )

    context = browser.contexts[0]
    cookies = context.cookies("https://google.com")

    # Same name can exist for several Google TLDs (.google.com, .google.fr, ...);
    # only the exact .google.com domain is the one Family Link's servers receive.
    lines = [f"{c['name']}={c['value']}" for c in cookies if c["domain"].lstrip(".") == "google.com"]
    names = sorted(c["name"] for c in cookies if c["domain"].lstrip(".") == "google.com")

    if "SAPISID" not in names:
        fail(
            "No SAPISID cookie found for google.com -- that Edge window isn't signed "
            "in to a Google account yet (or signed out since). Sign in at "
            "https://familylink.google.com in that window, then run this again."
        )

    OUT_PATH.write_text("; ".join(lines), encoding="utf-8")
    print(f"Wrote {len(lines)} google.com cookies to {OUT_PATH}")
    print("Names:", names)
