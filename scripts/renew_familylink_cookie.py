#!/usr/bin/env python3
"""Renew the Family Link module's Google session, end to end, on Windows, macOS or Linux.

    python scripts/renew_familylink_cookie.py

What it does, in order:

0. **Asks for your Kids-TaDa Admin's address** (the parents' dashboard, for example
   `http://192.168.1.20:9999`). The Family Link module runs on the same machine, on port 8004.
1. **Opens Firefox** with a brand-new, empty profile of its own, on familylink.google.com.
   Firefox, not Edge or Chrome: those tie a Google session to the computer's security chip
   (device-bound sessions), so a session copied out of them can't be renewed and dies about
   2 hours later, however often the module refreshes it. Firefox doesn't do that.
   Your everyday Firefox is untouched and can stay open.
2. **You sign in by hand**, with the parent account that manages the children, 2-step
   verification included. Nothing here types into Google: an automated sign-in gets blocked.
3. As soon as the profile holds a signed-in session, it **reads the cookies** from the
   profile's own cookie file. Only their names are printed, never their values.
4. **Closes that Firefox without signing out, and deletes the profile.** From then on the
   NAS module is the only holder of the session. A browser still open on it would compete
   with the module's own refreshes.
5. **Sends the cookie to the module** (`POST /admin/cookie` on port 8004), then asks the
   module whether Google accepts it.

Nothing is written to disk except Firefox's own temporary profile, which is deleted in
step 4. Needs only Python 3.9+ and Firefox: no extra package.

Options:
    --nas HOST        skip the question: the NAS's address, or the module's full URL
                      (port 8004 by default)
    --firefox PATH    where Firefox is, if it isn't found by itself
    --wait MINUTES    how long to wait for the sign-in (default 10)
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

FAMILY_LINK = "https://familylink.google.com/"
# The account's own cookies: once these are in the profile, the sign-in is done.
# (Firefox never gets __Secure-1PSIDTS at sign-in: Google gives it to Chromium browsers.)
SIGNED_IN = {"SAPISID", "__Secure-1PSID", "__Host-1PLSID"}
DEFAULT_MODULE_URL = "http://localhost:8004"


def say(message: str = "") -> None:
    print(message, flush=True)


def fail(message: str) -> None:
    print(f"\n!! {message}", file=sys.stderr, flush=True)
    sys.exit(1)


# ─── Finding and running Firefox ──────────────────────────────────────────────


def find_firefox(given: str | None) -> Path:
    if given:
        path = Path(given)
        if not path.exists():
            fail(f"No Firefox at {path}.")
        return path
    system = platform.system()
    candidates: list[Path] = []
    if system == "Windows":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                     os.environ.get("LOCALAPPDATA")):
            if base:
                candidates.append(Path(base) / "Mozilla Firefox" / "firefox.exe")
    elif system == "Darwin":
        candidates += [Path("/Applications/Firefox.app/Contents/MacOS/firefox"),
                       Path.home() / "Applications/Firefox.app/Contents/MacOS/firefox"]
    on_path = shutil.which("firefox")
    if on_path:
        candidates.append(Path(on_path))
    for path in candidates:
        if path.exists():
            return path
    fail("Firefox isn't installed, or wasn't found. Install it from https://www.mozilla.org/firefox/ "
         "or give its path with --firefox.")
    raise AssertionError  # unreachable: fail() exits


def start_firefox(firefox: Path, profile: Path) -> subprocess.Popen:
    # -no-remote: a separate Firefox, even if your everyday one is open.
    return subprocess.Popen([str(firefox), "-profile", str(profile), "-no-remote", FAMILY_LINK],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def close_firefox(process: subprocess.Popen, profile: Path) -> None:
    """Ends that Firefox, every process of it. Firefox may restart itself while it sets up a
    new profile, so the process started here isn't always the window on screen: anything
    running on this profile is closed too."""
    process.terminate()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
    if platform.system() == "Windows":
        needle = str(profile).replace("'", "''")
        command = (
            "Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | "
            f"Where-Object {{ $_.CommandLine -like '*{needle}*' }} | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", command], check=False, capture_output=True)
    else:
        subprocess.run(["pkill", "-f", str(profile)], check=False, capture_output=True)
    time.sleep(2)


# ─── Reading the cookies ──────────────────────────────────────────────────────


def read_cookies(profile: Path) -> list[tuple[str, str, str]]:
    """(host, name, value) of every Google cookie in the profile, read from a copy of its
    cookie database: Firefox keeps the file open and writes through a write-ahead log."""
    db = profile / "cookies.sqlite"
    if not db.exists():
        return []
    copy = Path(tempfile.mkdtemp(prefix="familylink-cookies-"))
    try:
        for suffix in ("", "-wal", "-shm"):
            source = profile / f"cookies.sqlite{suffix}"
            if source.exists():
                shutil.copy2(source, copy / source.name)
        connection = sqlite3.connect(copy / "cookies.sqlite")
        try:
            rows = connection.execute("SELECT host, name, value FROM moz_cookies").fetchall()
        finally:
            connection.close()
    except (OSError, sqlite3.Error):
        return []  # caught mid-write: the next round reads it
    finally:
        shutil.rmtree(copy, ignore_errors=True)
    return [(host, name, value) for host, name, value in rows if "google." in host]


def cookie_header(cookies: list[tuple[str, str, str]]) -> str:
    """The module's format: `name=value; …` of the cookies Google sends to google.com itself.
    Only the exact `.google.com` domain: regional ones (`.google.fr`) hold other values."""
    pairs = {name: value for host, name, value in cookies if host.lstrip(".") == "google.com"}
    return "; ".join(f"{name}={value}" for name, value in sorted(pairs.items()))


def wait_for_sign_in(profile: Path, minutes: float) -> list[tuple[str, str, str]]:
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        cookies = read_cookies(profile)
        if SIGNED_IN <= {name for _, name, _ in cookies}:
            time.sleep(10)  # let the sign-in finish setting its last cookies
            return read_cookies(profile)
        time.sleep(3)
    return []


# ─── Talking to the module ────────────────────────────────────────────────────


def ask_admin_url() -> str:
    """Asks for the Admin's address and returns the Family Link module's, on the same host."""
    say("What is the URL of your Kids-TaDa admin (the parents' dashboard)?")
    say("  For example http://192.168.1.20:9999 (the address you open Admin with).")
    while True:
        try:
            answer = input("  Admin URL: ").strip()
        except EOFError:
            fail("No answer. Run this again, or give the NAS's address with --nas.")
        if not answer:
            continue
        parsed = urllib.parse.urlparse(answer if "://" in answer else f"http://{answer}")
        if parsed.hostname:
            module = f"{parsed.scheme}://{parsed.hostname}:8004"
            say(f"  The Family Link module should be at {module}.")
            return module
        say("  That doesn't look like an address. Try again, for example http://192.168.1.20:9999")


def module_url(given: str | None) -> str:
    raw = (given or os.environ.get("FAMILYLINK_MODULE_URL") or DEFAULT_MODULE_URL).strip().rstrip("/")
    if "://" not in raw:
        raw = f"http://{raw}"
    host_part = raw.split("://", 1)[1]
    if ":" not in host_part.split("/", 1)[0]:
        raw = f"{raw}:8004"
    return raw


def call(url: str, payload: dict | None = None, timeout: float = 20) -> tuple[int | None, dict]:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                                     headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        return exc.code, {}
    except (urllib.error.URLError, OSError, ValueError):
        return None, {}


def check_module(base: str) -> None:
    status, body = call(f"{base}/health", timeout=8)
    if status is None:
        fail(f"Can't reach the Family Link module at {base}. Is the NAS on, is that Admin's address, "
             "and is the Family Link module running (COMPOSE_PROFILES=familylink)?")
    if body.get("provider") not in (None, "familylink"):
        fail(f"{base} answers, but it isn't the Family Link module.")


def send_and_confirm(base: str, header: str) -> bool:
    status, body = call(f"{base}/admin/cookie", {"cookie": header})
    if status != 200:
        fail(f"The module refused the cookie (HTTP {status}). Nothing was changed on the NAS.")
    say(f"Sent to the module: {body.get('status', 'ok')}.")
    for _ in range(6):
        status, body = call(f"{base}/admin/status", timeout=30)
        if body.get("cookie_valid") is True:
            return True
        if body.get("cookie_valid") is False:
            say(f"The module says: {body.get('detail', 'Google refused the session.')}")
            return False
        time.sleep(5)
    say("The module didn't confirm yet. Check Admin → Famille → Incitations → Temps d'écran Family Link in a minute.")
    return False


# ─── Main ─────────────────────────────────────────────────────────────────────


def main() -> None:
    # A Windows console's default code page can't print "→" or "✅": never crash on that.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Renew the Family Link module's Google session with Firefox.")
    parser.add_argument("--nas", help="the NAS's address or the module's URL (port 8004 by default)")
    parser.add_argument("--firefox", help="path to Firefox, if it isn't found by itself")
    parser.add_argument("--wait", type=float, default=10, help="minutes to wait for the sign-in (10)")
    args = parser.parse_args()

    base = module_url(args.nas) if args.nas else ask_admin_url()
    say(f"\n1/5  Checking the Family Link module at {base}…")
    check_module(base)

    firefox = find_firefox(args.firefox)
    # In the home folder, not the system temp: Linux's snap Firefox can't see /tmp, nor hidden
    # folders in the home folder.
    profile = Path(tempfile.mkdtemp(prefix="familylink-renew-", dir=Path.home()))
    say("2/5  Opening Firefox with an empty profile of its own.")
    say("     → Sign in at familylink.google.com with the parent account, in that window.")
    say(f"     Waiting up to {args.wait:g} minutes…")
    process = start_firefox(firefox, profile)
    try:
        cookies = wait_for_sign_in(profile, args.wait)
        if cookies:
            names = sorted({name for host, name, _ in cookies if host.lstrip(".") == "google.com"})
            say(f"3/5  Signed in. {len(names)} google.com cookies read (names only): {', '.join(names)}")
            if any(name.endswith("PSIDRTS") for name in names):
                say("     ⚠️ This session is device-bound: it may not outlive 2 hours on the NAS.")
    finally:
        say("4/5  Closing that Firefox (not signing out) and deleting its profile.")
        close_firefox(process, profile)
        shutil.rmtree(profile, ignore_errors=True)
    if not cookies:
        fail("No sign-in seen in time. Run this again when you're ready. Nothing was sent.")

    header = cookie_header(cookies)

    say("5/5  Sending it to the module…")
    ok = send_and_confirm(base, header)
    del header  # drop the only copy of the session from memory
    if ok:
        say("\n✅ Done. Google accepts the new session. The module refreshes it by itself from now on;")
        say("   the kiosk's ⚙️ goes back to normal within a few minutes.")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
