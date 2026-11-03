#!/usr/bin/env python3
"""Family Link — list my children, their devices and their apps (READ-ONLY).

Spike for ADR-0046 step 2. Run it on your own computer. It changes nothing in
Family Link: it only sends two GET requests.

How it signs in
---------------
No username or password. It reuses the browser session of the **parent Google
account that manages the children in Family Link**, i.e. the account you use in
the Family Link app. You copy that session's cookies once from your browser
into a local file; the script reads that file. The cookies are never printed.

Get the cookies (Chrome or Edge, on a computer)
-----------------------------------------------
1. Sign in to https://familylink.google.com with the parent account.
2. Press F12 → "Network" tab → reload the page (F5).
3. In the filter box type:  kidsmanagement
4. Click any request to kidsmanagement-pa.clients6.google.com.
5. "Headers" → "Request Headers" → the line "cookie:" → right-click → Copy value.
6. Paste it alone into a text file, e.g.  familylink-cookies.txt
   Also accepted: the cookie table copied from F12 → "Application" → "Cookies"
   (select all rows, copy, paste), or a Netscape cookies.txt from an extension.

Treat that file like a password: it opens your whole Google account. Delete it
when you are done, or sign out of that browser session to cancel it.

Run
---
    python3 scripts/familylink_list.py familylink-cookies.txt
    python3 scripts/familylink_list.py familylink-cookies.txt --dump familylink-raw.json   # also save raw answers

Needs Python 3.9+, nothing to install.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

BASE_URL = "https://kidsmanagement-pa.clients6.google.com/kidsmanagement/v1"
ORIGIN = "https://familylink.google.com"
# The public key the Family Link web app itself sends (same value the
# HAFamilyLink project uses). It identifies the web app, not you.
API_KEY = "AIzaSyAQb1gupaJhY3CXQy2xmTwJMcjmot3M2hw"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


# ─── Cookies ──────────────────────────────────────────────────────────────────


def load_cookies(path: Path) -> dict[str, str]:
    """A raw `cookie:` header value, or a Netscape cookies.txt file."""
    # utf-8-sig drops the invisible marker Windows Notepad puts at the start of a file.
    text = path.read_text(encoding="utf-8-sig").replace("\r", "").strip()
    if text.lower().startswith("cookie:"):
        text = text[len("cookie:"):].strip()
    cookies: dict[str, str] = {}
    lines = [line for line in text.split("\n") if line.strip()]
    # The cookie table copied from DevTools → Application → Cookies:
    # name <tab> value <tab> domain <tab> path <tab> expires ...
    devtools = any(
        len(p) >= 4 and "google." in p[2] and p[3].startswith("/")
        for p in (line.split("\t") for line in lines)
    )
    netscape = not devtools and any(line.count("\t") >= 6 for line in lines)
    if devtools:
        # Same cookie name on several domains (.google.com, .google.fr): keep .google.com,
        # which is the one the Family Link server receives.
        for line in lines:
            parts = line.split("\t")
            if len(parts) < 4 or "google." not in parts[2]:
                continue
            name, value, domain = parts[0].strip(), parts[1].strip(), parts[2].strip()
            if name and value and (name not in cookies or domain == ".google.com"):
                cookies[name] = value
    elif netscape:
        for line in lines:
            if line.startswith("#HttpOnly_"):
                line = line[len("#HttpOnly_"):]
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 7 and "google." in parts[0]:
                cookies[parts[5]] = parts[6]
    else:
        for part in text.replace("\n", "").split(";"):
            if "=" in part:
                name, value = part.strip().split("=", 1)
                cookies[name] = value
    kind = "DevTools cookie table" if devtools else "cookies.txt" if netscape else "cookie header"
    # Names only, never values: enough to see what went wrong without leaking anything.
    print(f"Cookie file read as: {kind}. Cookie names found: {', '.join(sorted(cookies)) or 'none'}")
    return cookies


def auth_headers(cookies: dict[str, str]) -> dict[str, str]:
    """Google's web apps sign each call with SAPISIDHASH = time + SHA-1(time SAPISID origin)."""
    sapisid = cookies.get("SAPISID") or cookies.get("__Secure-3PAPISID")
    if not sapisid:
        sys.exit(
            "No SAPISID cookie found in the file. Copy the 'cookie' header of a request to "
            "kidsmanagement-pa.clients6.google.com while signed in (see the top of this script)."
        )
    timestamp = int(time.time())
    digest = hashlib.sha1(f"{timestamp} {sapisid} {ORIGIN}".encode()).hexdigest()
    return {
        "Authorization": f"SAPISIDHASH {timestamp}_{digest}",
        "Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items()),
        "Origin": ORIGIN,
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-AuthUser": "0",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }


# ─── Calls (GET only) ─────────────────────────────────────────────────────────


def get(path: str, headers: dict[str, str], params: list[tuple[str, str]] | None = None) -> dict:
    url = f"{BASE_URL}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    print(f"→ GET {url}")
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            print(f"  ← HTTP {response.status}")
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")[:500]
        print(f"  ← HTTP {err.code}: {body}")
        if err.code in (401, 403):
            sys.exit(
                "Google refused the session. Copy fresh cookies (signed in as the PARENT account "
                "that manages the children) and try again."
            )
        sys.exit(1)


def fmt_ms(ms) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return "?"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("cookie_file", type=Path)
    parser.add_argument("--dump", type=Path, help="save the raw JSON answers to this file")
    args = parser.parse_args()

    headers = auth_headers(load_cookies(args.cookie_file))
    raw: dict[str, object] = {}

    members = get("families/mine/members", headers)
    raw["members"] = members
    children = [
        m for m in members.get("members", [])
        if (m.get("memberSupervisionInfo") or {}).get("isSupervisedMember")
    ]
    parents = [m for m in members.get("members", []) if m not in children]
    print()
    print("Signed-in family:", ", ".join(m.get("profile", {}).get("displayName", "?") for m in parents) or "?")
    if not children:
        sys.exit("No supervised child found. Is this the parent account that manages them?")

    for child in children:
        child_id = child["userId"]
        name = child.get("profile", {}).get("displayName", "?")
        print()
        print("=" * 70)
        print(f"CHILD  {name}   (id {child_id})")
        print("=" * 70)

        data = get(
            f"people/{child_id}/appsandusage", headers,
            [("capabilities", "CAPABILITY_APP_USAGE_SESSION"),
             ("capabilities", "CAPABILITY_SUPERVISION_CAPABILITIES")],
        )
        raw[f"appsandusage:{name}"] = data

        devices = data.get("deviceInfo", [])
        print(f"\n  Devices ({len(devices)}):")
        for d in devices:
            info = d.get("displayInfo", {})
            print(
                f"    - {info.get('friendlyName', '?'):<25} model {info.get('model', '?'):<20} "
                f"last active {fmt_ms(info.get('lastActivityTimeMillis'))}   id {d.get('deviceId')}"
            )

        apps = sorted(data.get("apps", []), key=lambda a: str(a.get("title", "")).lower())
        print(f"\n  Apps ({len(apps)}):")
        for a in apps:
            setting = a.get("supervisionSetting", {}) or {}
            state = []
            if setting.get("hidden"):
                state.append("BLOCKED")
            if setting.get("usageLimit"):
                state.append(f"limit {json.dumps(setting['usageLimit'])}")
            if setting.get("alwaysAllowedAppInfo"):
                state.append("always allowed")
            print(f"    - {str(a.get('title', '?')):<30} {a.get('packageName', '?'):<45} {' · '.join(state)}")

    if args.dump:
        args.dump.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nRaw answers saved to {args.dump} (contains your children's data, keep it private).")


if __name__ == "__main__":
    main()
