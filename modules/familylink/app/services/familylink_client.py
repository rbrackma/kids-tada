"""Family Link API client (ADR-0046 step 3).

This is the production port of the throw-away spike at
scripts/familylink_write_spike.py and scripts/familylink_list.py (ADR-0046
step 2) -- see docs/spikes/familylink-write-spike.md for how those results
were obtained. Key facts carried over from the spike, not rediscovered here:

- Reads work with a bare ``Authorization: SAPISIDHASH <hash>`` and
  ``Content-Type: application/json``; **writes need
  ``Content-Type: application/json+protobuf``** or Google answers a
  confusing 400.
- The cookie file's ``SAPISID`` must be read preferring the exact
  ``google.com`` domain over a regional TLD (``.google.fr``, ...), because
  the same cookie name can legitimately exist for both and only the
  ``google.com`` value is the one Google's servers honour.
- The cookie is never logged, only the cookie *names* found, and only at
  debug level.

This is an unofficial, reverse-engineered API with no stability guarantee --
see the ADR's own disclaimer.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

logger = logging.getLogger("uvicorn.error")

BASE_URL = "https://kidsmanagement-pa.clients6.google.com/kidsmanagement/v1"
ORIGIN = "https://familylink.google.com"
# The public key the Family Link web app itself sends (same value the
# HAFamilyLink project uses). It identifies the web app, not the caller.
API_KEY = "AIzaSyAQb1gupaJhY3CXQy2xmTwJMcjmot3M2hw"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

APPSANDUSAGE_PARAMS = [
    ("capabilities", "CAPABILITY_APP_USAGE_SESSION"),
    ("capabilities", "CAPABILITY_SUPERVISION_CAPABILITIES"),
]


class FamilyLinkError(Exception):
    """A call failed for a reason other than an expired session."""


class FamilyLinkAuthError(FamilyLinkError):
    """401/403 -- the cookie file is missing, invalid or expired (ADR-0046 Q4)."""


def bootstrap_cookie_from_env(path: Path, initial_cookie: str) -> bool:
    """One-time seed from FAMILYLINK_INITIAL_COOKIE (see app/core/config.py's
    docstring for the security trade-off this accepts, and the "review by
    end of 2026" note). Writes the cookie file only if it does not exist
    yet -- so a later refresh pasted through POST /admin/cookie is never
    silently overwritten by a stale .env value on the next restart. Returns
    whether it actually wrote anything."""
    if path.exists() or not initial_cookie:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(initial_cookie, encoding="utf-8")
    logger.info("Seeded %s from FAMILYLINK_INITIAL_COOKIE (first run only)", path)
    return True


def load_cookies(path: Path) -> dict[str, str]:
    """A raw `cookie:` header value, a DevTools cookie table, or a Netscape
    cookies.txt file. Identical logic to scripts/familylink_list.py --
    ported rather than imported, since this module has no dependency on the
    repo-root scripts/ directory."""
    text = path.read_text(encoding="utf-8-sig").replace("\r", "").strip()
    if text.lower().startswith("cookie:"):
        text = text[len("cookie:"):].strip()
    cookies: dict[str, str] = {}
    lines = [line for line in text.split("\n") if line.strip()]
    devtools = any(
        len(p) >= 4 and "google." in p[2] and p[3].startswith("/")
        for p in (line.split("\t") for line in lines)
    )
    netscape = not devtools and any(line.count("\t") >= 6 for line in lines)
    if devtools:
        # Same cookie name on several domains (.google.com, .google.fr): keep
        # .google.com, which is the one the Family Link server receives.
        for line in lines:
            parts = line.split("\t")
            if len(parts) < 4 or "google." not in parts[2]:
                continue
            name, value, domain = parts[0].strip(), parts[1].strip(), parts[2].strip()
            if name and value and (name not in cookies or domain == ".google.com"):
                cookies[name] = value
    elif netscape:
        for line in lines:
            line = line.removeprefix("#HttpOnly_")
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
    logger.debug("Cookie file read as: %s. Cookie names found: %s", kind, ", ".join(sorted(cookies)) or "none")
    return cookies


def auth_headers(cookies: dict[str, str]) -> dict[str, str]:
    """Google's web apps sign each call with SAPISIDHASH = time + SHA-1(time SAPISID origin)."""
    sapisid = cookies.get("SAPISID") or cookies.get("__Secure-3PAPISID")
    if not sapisid:
        raise FamilyLinkAuthError(
            "No SAPISID cookie found in the file. Paste a fresh cookie export "
            "(docs/spikes/familylink-write-spike.md step 0)."
        )
    timestamp = int(time.time())
    digest = hashlib.sha1(f"{timestamp} {sapisid} {ORIGIN}".encode()).hexdigest()
    return {
        "Authorization": f"SAPISIDHASH {timestamp}_{digest}",
        "Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items()),
        "Origin": ORIGIN,
        "X-Goog-Api-Key": API_KEY,
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }


class FamilyLinkClient:
    """One client per call -- cheap (no persistent connection) and always
    reads the cookie file fresh, so a cookie paste takes effect on the very
    next call without restarting anything."""

    def __init__(self, cookie_file: Path) -> None:
        self.cookie_file = cookie_file

    def _headers(self) -> dict[str, str]:
        if not self.cookie_file.exists():
            raise FamilyLinkAuthError(f"No cookie file at {self.cookie_file}.")
        return auth_headers(load_cookies(self.cookie_file))

    def _call(
        self,
        method: str,
        path: str,
        params: list[tuple[str, str]] | None = None,
        body: object = None,
        http_method_override: str | None = None,
    ) -> tuple[int, object]:
        url = f"{BASE_URL}/{path}"
        query = list(params or [])
        if http_method_override:
            query.append(("$httpMethod", http_method_override))
        if query:
            url += "?" + urllib.parse.urlencode(query)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = self._headers()
        if data is not None:
            # Writes are JSPB (positional-array JSON); plain application/json,
            # which reads are happy with, gets rejected with a confusing 400.
            headers = {**headers, "Content-Type": "application/json+protobuf"}
        logger.debug("-> %s %s", method, url.split("?")[0])
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            body_text = err.read().decode("utf-8", errors="replace")[:500]
            logger.warning("<- HTTP %s for %s %s: %s", err.code, method, path, body_text[:200])
            if err.code in (401, 403):
                raise FamilyLinkAuthError(
                    f"Google refused the session (HTTP {err.code}). Cookie may have expired."
                ) from err
            return err.code, None

    def health_check(self) -> bool:
        """One cheap read call (ADR-0046 step 3's health contract). Raises
        FamilyLinkAuthError on an expired/invalid cookie; any other problem
        propagates as FamilyLinkError, both of which the caller treats as
        "not healthy" but can tell apart in the detail message."""
        status, _ = self._call("GET", "families/mine/members")
        if status != 200:
            raise FamilyLinkError(f"Unexpected status {status} from families/mine/members")
        return True

    def get_app_usage_limit(self, child_id: str, package_name: str) -> dict | None:
        status, data = self._call("GET", f"people/{child_id}/appsandusage", params=APPSANDUSAGE_PARAMS)
        if status != 200 or not data:
            raise FamilyLinkError(f"Could not read apps/usage for child {child_id} (HTTP {status})")
        for app in data.get("apps", []):
            if app.get("packageName") == package_name:
                return (app.get("supervisionSetting") or {}).get("usageLimit")
        return None

    def get_catalog(self, child_id: str) -> dict:
        """Every device and app Family Link reports for this child right now --
        for an Admin dropdown to pick a real id from, instead of a parent
        hand-typing a label that has to separately match FAMILYLINK_CHILD_N_*
        in .env. Same call as get_app_usage_limit, unfiltered."""
        status, data = self._call("GET", f"people/{child_id}/appsandusage", params=APPSANDUSAGE_PARAMS)
        if status != 200 or not data:
            raise FamilyLinkError(f"Could not read the catalog for child {child_id} (HTTP {status})")
        devices = [
            {"id": d.get("deviceId"), "label": (d.get("displayInfo") or {}).get("friendlyName") or "?"}
            for d in data.get("deviceInfo", [])
        ]
        apps = sorted(
            (
                {"package": a.get("packageName"), "label": a.get("title") or "?"}
                for a in data.get("apps", [])
            ),
            key=lambda a: a["label"].lower(),
        )
        return {"devices": devices, "apps": apps}

    def set_app_limit(self, child_id: str, package_name: str, minutes: int | None) -> None:
        """minutes=None disables the limit (the app follows the device's own limit)."""
        inner = [[package_name]] if minutes is None else [[package_name], None, [minutes, 1]]
        status, _ = self._call("POST", f"people/{child_id}/apps:updateRestrictions", body=[child_id, [inner]])
        if status != 200:
            raise FamilyLinkError(f"Setting {package_name}'s limit to {minutes} failed (HTTP {status})")

    def grant_bonus_time(self, child_id: str, device_id: str, minutes: int) -> str | None:
        """Grants Family Link's own device-wide bonus time (confirmed
        device-wide, not per-app, in the step-2 spike). Returns the override
        id so it can be cancelled, or None if the response shape was
        unexpected (still granted -- cancel by hand in that case)."""
        bonus_seconds = minutes * 60
        body = [
            None, child_id,
            [[None, None, 10, device_id, None, None, None, None, None, None, None, None, None,
              [[bonus_seconds, 0]]]],
            [1],
        ]
        status, response = self._call("POST", f"people/{child_id}/timeLimitOverrides:batchCreate", body=body)
        if status != 200:
            raise FamilyLinkError(f"Granting {minutes}min bonus on device {device_id} failed (HTTP {status})")
        # response shape: [[None, serverTimestamp], [[override_id, createdMs, 10, deviceId, ...], ...]]
        try:
            return response[1][0][0]
        except (IndexError, TypeError, KeyError):
            logger.warning("Bonus granted but could not parse the override id from: %r", response)
            return None

    def cancel_override(self, child_id: str, override_id: str) -> None:
        status, _ = self._call(
            "POST", f"people/{child_id}/timeLimitOverride/{override_id}", http_method_override="DELETE",
        )
        if status != 200:
            raise FamilyLinkError(f"Cancelling override {override_id} failed (HTTP {status})")


def next_midnight(tz_name: str) -> datetime:
    """The end of today, local to `tz_name` -- i.e. tomorrow's 00:00, exactly
    the "valid until the end of the day" reward semantics ADR-0046 step 1
    already uses. Returned as a naive UTC-equivalent datetime (SQLite stores
    no tz; the whole module compares in this one timezone, set by
    FAMILYLINK_TIMEZONE)."""
    from zoneinfo import ZoneInfo

    now_local = datetime.now(ZoneInfo(tz_name))
    midnight_local = (now_local + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return midnight_local.astimezone(UTC).replace(tzinfo=None)
