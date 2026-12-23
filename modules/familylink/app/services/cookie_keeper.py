"""Keeps the pasted Google session alive (ADR-0052).

A browser signed in to Google swaps one session cookie, ``__Secure-1PSIDTS`` (and its
``3P`` twin), for a fresh one every ten minutes or so, by calling
``accounts.google.com/RotateCookies``, and stores whatever ``Set-Cookie`` comes back. A
copy that is only ever *read* -- what this module did until now -- goes stale and Google
drops it, typically within the hour.

So the module does what the browser does: every ``FAMILYLINK_COOKIE_ROTATE_SECONDS`` it
calls RotateCookies with the cookies it holds and writes the refreshed values back into
its cookie file. Same technique as the gemini-webapi and notebooklm-py projects.

Limit: a cookie taken from a browser that binds Google's session to the PC's hardware
(Chrome 146+ on Windows, "Device Bound Session Credentials") can't be refreshed anywhere
else; Google refuses the rotation. Export from a browser without it, e.g. Firefox.

Cookie values are never logged -- only names, and outcomes.
"""

from __future__ import annotations

import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from http.cookies import SimpleCookie
from pathlib import Path

from app.services.familylink_client import USER_AGENT, FamilyLinkAuthError, load_cookies
from app.services.secret_file import write_secret

logger = logging.getLogger("uvicorn.error")

ROTATE_URL = "https://accounts.google.com/RotateCookies"
# What Google's own pages send; the body carries no account data.
ROTATE_BODY = b'[000,"-0000000000000000000"]'


@dataclass
class Rotation:
    outcome: str  # "rotated" | "unchanged" | "refused" | "failed" | "no-cookie"
    renewed: list[str]  # cookie names Google sent back (never values)


def parse_set_cookies(headers: list[str]) -> dict[str, str]:
    """Name -> value from ``Set-Cookie`` header lines. A cookie Google *deletes*
    (empty value, or an expiry in the past) is left out, never written back as empty."""
    fresh: dict[str, str] = {}
    for line in headers:
        jar: SimpleCookie = SimpleCookie()
        try:
            jar.load(line)
        except Exception:  # noqa: BLE001 - one odd header must not lose the others
            logger.debug("Cookie rotation: skipped a Set-Cookie header it could not read")
            continue
        for name, morsel in jar.items():
            expires = morsel["expires"]
            deleting = morsel.value == "" or morsel["max-age"] == "0" or "1970" in expires
            if not deleting:
                fresh[name] = morsel.value
    return fresh


def write_cookie_header(path: Path, cookies: dict[str, str]) -> None:
    """Rewrites the cookie file as one ``name=value; ...`` line (a format load_cookies
    reads), atomically: a crash mid-write never leaves half a session behind."""
    write_secret(path, "; ".join(f"{k}={v}" for k, v in cookies.items()), renewal=True)


def rotate(cookie_file: Path, opener=urllib.request.urlopen) -> Rotation:
    if not cookie_file.exists():
        return Rotation("no-cookie", [])
    try:
        cookies = load_cookies(cookie_file)
    except FamilyLinkAuthError as err:  # its key is gone: only a new cookie helps
        logger.warning("Cookie rotation: %s", err)
        return Rotation("failed", [])
    request = urllib.request.Request(
        ROTATE_URL,
        data=ROTATE_BODY,
        method="POST",
        headers={
            "Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items()),
            "Content-Type": "application/json",
            "Origin": "https://accounts.google.com",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with opener(request, timeout=30) as response:
            set_cookies = response.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as err:
        if err.code in (401, 403):
            return Rotation("refused", [])
        logger.warning("Cookie rotation: HTTP %s from Google", err.code)
        return Rotation("failed", [])
    except OSError as err:
        logger.warning("Cookie rotation: Google unreachable (%s)", err)
        return Rotation("failed", [])

    fresh = parse_set_cookies(set_cookies)
    changed = {k: v for k, v in fresh.items() if cookies.get(k) != v}
    if not changed:
        return Rotation("unchanged", sorted(fresh))
    write_cookie_header(cookie_file, {**cookies, **changed})
    return Rotation("rotated", sorted(changed))


# ─── How long a pasted cookie lives ──────────────────────────────────────────────

def pasted_at_file(cookie_file: Path) -> Path:
    return cookie_file.with_name(cookie_file.name + ".pasted-at")


def mark_pasted(cookie_file: Path, now: datetime | None = None) -> None:
    pasted_at_file(cookie_file).write_text((now or datetime.now(UTC)).isoformat(), encoding="utf-8")


def pasted_at(cookie_file: Path) -> datetime | None:
    """When the cookie was pasted (UTC, naive), if known."""
    try:
        value = datetime.fromisoformat(pasted_at_file(cookie_file).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def age_text(cookie_file: Path, now: datetime | None = None) -> str:
    """" (pasted 2 h 05 min ago)" for the log, or "" when the paste time isn't known."""
    try:
        pasted = datetime.fromisoformat(pasted_at_file(cookie_file).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return ""
    minutes = int(((now or datetime.now(UTC)) - pasted).total_seconds() // 60)
    hours, minutes = divmod(max(minutes, 0), 60)
    return f" (pasted {hours} h {minutes:02d} min ago)" if hours else f" (pasted {minutes} min ago)"
