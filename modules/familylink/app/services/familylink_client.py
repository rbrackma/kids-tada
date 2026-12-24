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
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.services.secret_file import SecretUnreadable, read_secret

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


def load_cookies(path: Path) -> dict[str, str]:
    """A raw `cookie:` header value, a DevTools cookie table, or a Netscape
    cookies.txt file. Identical logic to scripts/familylink_list.py --
    ported rather than imported, since this module has no dependency on the
    repo-root scripts/ directory."""
    try:
        text = read_secret(path).replace("\r", "").strip()
    except SecretUnreadable as exc:
        raise FamilyLinkAuthError(str(exc)) from exc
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

    def get_members(self) -> list[dict]:
        """The family: [{id, name, child}], `child` for a supervised member."""
        status, data = self._call("GET", "families/mine/members")
        members = data.get("members") if isinstance(data, dict) else None
        if status != 200 or not isinstance(members, list):
            raise FamilyLinkError(f"Google didn't list the family (HTTP {status})")
        return [
            {
                "id": str(m.get("userId")),
                "name": str((m.get("profile") or {}).get("displayName") or ""),
                "child": bool((m.get("memberSupervisionInfo") or {}).get("isSupervisedMember")),
            }
            for m in members if isinstance(m, dict) and m.get("userId")
        ]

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
        hand-typing a label that has to separately match a name kept with the child's link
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

    def get_apps_and_usage(self, child_id: str) -> dict:
        """The same call, as Google answers it: see parse_app_limits."""
        status, data = self._call("GET", f"people/{child_id}/appsandusage", params=APPSANDUSAGE_PARAMS)
        if status != 200 or not isinstance(data, dict):
            raise FamilyLinkError(f"Could not read the apps (HTTP {status})")
        return data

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


    def get_today(self, person_id: str) -> dict:
        status, data = self._call(
            "GET", f"people/{person_id}/appliedTimeLimits",
            params=[("capabilities", "TIME_LIMIT_CLIENT_CAPABILITY_SCHOOLTIME")],
        )
        if status != 200 or not isinstance(data, dict):
            raise FamilyLinkError(f"Could not read today's applied limits (HTTP {status})")
        return parse_applied_time_limits(data)

    def set_bedtime(self, person_id: str, slot: str, start: str, end: str) -> None:
        """One weekday's bedtime ("HH:MM" -> "HH:MM", may cross midnight); `slot` is that
        day's live bedtime id. Verified live: applied at once, Google merges the day into
        the week."""
        (sh, sm), (eh, em) = (tuple(int(x) for x in t.split(":")) for t in (start, end))
        body = [None, person_id, [[None, None, None, [[slot, [sh, sm], [eh, em]]]], None, None, None, []], None, [1]]
        status, _ = self._call("PUT", f"people/{person_id}/timeLimit:update", body=body, http_method_override="PUT")
        if status != 200:
            raise FamilyLinkError(f"Setting the bedtime failed (HTTP {status})")

    # ── weekly schedule (see the module-level notes on parse_time_limits) ──

    def _time_limits_call(self, person_id: str) -> dict:
        status, data = self._call(
            "GET", f"people/{person_id}/timeLimit",
            params=[("capabilities", "TIME_LIMIT_CLIENT_CAPABILITY_SCHOOLTIME"),
                    ("timeLimitKey.type", "SUPERVISED_DEVICES")],
        )
        if status != 200 or not isinstance(data, dict):
            raise FamilyLinkError(f"Could not read the time limits (HTTP {status})")
        return data


    def get_time_limits(self, person_id: str) -> dict:
        return parse_time_limits(self._time_limits_call(person_id))


    def set_daily_limit(self, person_id: str, slot: str, minutes: int, limits_on: bool = True) -> None:
        """One weekday's quota (`slot` is that day's live id, e.g. "CAEQAQ"); Google merges it
        into the week. Sends the global state with it, as the web app does."""
        body = [None, person_id, [None, [[LIMIT_ON if limits_on else LIMIT_OFF, None, None, [[slot, int(minutes)]]]]], None, [1]]
        status, _ = self._call("PUT", f"people/{person_id}/timeLimit:update", body=body, http_method_override="PUT")
        if status != 200:
            raise FamilyLinkError(f"Setting the daily limit failed (HTTP {status})")


    def set_daily_limits_enabled(self, person_id: str, on: bool) -> None:
        body = [None, person_id, [None, [[LIMIT_ON if on else LIMIT_OFF, None, None, None]]], None, [1]]
        status, _ = self._call("PUT", f"people/{person_id}/timeLimit:update", body=body, http_method_override="PUT")
        if status != 200:
            raise FamilyLinkError(f"Turning the daily limit {'on' if on else 'off'} failed (HTTP {status})")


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


# ─── Weekly schedule (daily limit per weekday, bedtime) ───────────────────────
#
# Read with GET people/{id}/timeLimit, which answers named JSON (checked against a real
# account, December 2026):
#   timeLimit.timeUsageLimits[0] = {state, resetsAt, entries: [{id, effectiveDay, state,
#                                   usageQuotaMins}, ...7]}  -- the daily limit, per CHILD
#   timeLimit.timeWindowLimit    = {state, entries: [{effectiveDay, state, startsAt, endsAt}]}
#                                   -- bedtime (the device is locked from startsAt to endsAt)
# Written with PUT people/{id}/timeLimit:update?$httpMethod=PUT in JSPB, the shapes the
# HAFamilyLink project (MIT) captured from the web app. Google answers 200 even for a write
# that did nothing (e.g. an account-specific day id), so a write only counts once a re-read
# shows it -- see app/api/schedule.py.

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
LIMIT_ON, LIMIT_OFF = 2, 1  # JSPB state values


def _hm(value: dict | None) -> str | None:
    if not value:
        return None
    return f"{int(value.get('hour', 0)):02d}:{int(value.get('minute', 0)):02d}"


_MODE_KINDS = {"downtimeMode": "bedtime", "schooltimeMode": "school"}


def _window_kind(entry: dict, modes: dict[str, str]) -> str:
    """Bedtime or school time: one list holds both (a real account had both, December
    2026). Told apart by the entry's supervision mode (downtimeMode / schooltimeMode), else
    by its id's prefix (CAEQ... = bedtime, CAMQ... = school time, as HAFamilyLink found)."""
    kind = _MODE_KINDS.get(modes.get(entry.get("supervisionModeId", ""), ""))
    if kind:
        return kind
    return "school" if str(entry.get("id", "")).startswith("CAMQ") else "bedtime"


def _window(entry: dict | None) -> dict | None:
    if not entry:
        return None
    return {
        "on": entry.get("state") == "timeLimitOn", "from": _hm(entry.get("startsAt")), "to": _hm(entry.get("endsAt")),
        "slot": entry.get("id"),  # this day's live id -- what a write must name
    }


def parse_time_limits(data: dict) -> dict:
    """The parts Admin shows, from GET timeLimit's JSON. Unknown/missing pieces become
    None rather than an exception, so a Google-side change degrades the view, not the call."""
    tl = (data or {}).get("timeLimit") or {}
    usage = (tl.get("timeUsageLimits") or [{}])[0]
    entries = {e.get("effectiveDay", "").lower(): e for e in usage.get("entries") or []}
    window = tl.get("timeWindowLimit") or {}
    modes = {m.get("id"): m.get("type") for m in tl.get("supervisionModes") or []}
    windows: dict[str, dict[str, dict]] = {"bedtime": {}, "school": {}}
    for w in window.get("entries") or []:
        windows[_window_kind(w, modes)][w.get("effectiveDay", "").lower()] = w
    days = []
    for day in WEEKDAYS:
        e = entries.get(day) or {}
        days.append({
            "day": day,
            "slot": e.get("id"),
            "limited": e.get("state") == "timeLimitOn" if e else None,
            "minutes": int(e["usageQuotaMins"]) if e.get("usageQuotaMins") is not None else None,
            "bedtime": _window(windows["bedtime"].get(day)),
            "school": _window(windows["school"].get(day)),
        })
    return {
        "limits_on": usage.get("state") == "timeLimitOn",
        "resets_at": _hm(usage.get("resetsAt")),
        "bedtime_on": window.get("state") == "timeLimitOn" if window else None,
        "days": days,
    }



def parse_usage(data: dict, since: date) -> dict[str, list[dict]]:
    """Seconds used per app on each day from `since` that Google still tells, for the stats (ADR-0088):
    {"2026-12-24": [{id, label, icon, seconds}]}. Same answer as parse_app_limits."""
    known = {a["package"]: a for a in parse_app_limits(data, since)}
    days: dict[str, dict[str, float]] = {}
    for session in data.get("appUsageSessions") or []:
        package = (session.get("appId") or {}).get("androidAppPackageName")
        try:
            day = date(**{k: int(session["date"][k]) for k in ("year", "month", "day")})
            seconds = float(str(session.get("usage", "0s")).removesuffix("s"))
        except (KeyError, TypeError, ValueError):
            continue
        if package and day >= since:
            of_day = days.setdefault(day.isoformat(), {})
            of_day[package] = of_day.get(package, 0) + seconds
    return {
        day: [
            {"id": p, "label": known.get(p, {}).get("label", p), "icon": known.get(p, {}).get("icon"), "seconds": round(s)}
            for p, s in sorted(apps.items()) if round(s) > 0
        ]
        for day, apps in sorted(days.items())
    }


def parse_app_limits(data: dict, today: date) -> list[dict]:
    """The child's apps by name: `state` is limited, always (allowed outside the limits), blocked
    or free; `minutes` the app's own limit; `used` the minutes today, None when Google sends none.
    Field names as HAFamilyLink reads them; a missing one leaves its part out."""
    seconds: dict[str, float] = {}
    for session in data.get("appUsageSessions") or []:
        day = session.get("date") or {}
        if (day.get("year"), day.get("month"), day.get("day")) != (today.year, today.month, today.day):
            continue
        package = (session.get("appId") or {}).get("androidAppPackageName")
        try:
            seconds[package] = seconds.get(package, 0) + float(str(session.get("usage", "0s")).removesuffix("s"))
        except ValueError:
            continue
    apps = []
    for app in data.get("apps") or []:
        package = app.get("packageName")
        if not package:
            continue
        setting = app.get("supervisionSetting") or {}
        limit = setting.get("usageLimit") or {}
        minutes = limit.get("dailyUsageLimitMins") if limit.get("enabled", True) else None
        icon = str(app.get("iconUrl") or "")
        apps.append({
            "package": package,
            "label": app.get("title") or package,
            "icon": icon if urllib.parse.urlsplit(icon).scheme == "https" else None,
            "state": "blocked" if setting.get("hidden") else "always" if setting.get("alwaysAllowedAppInfo")
            else "limited" if minutes is not None else "free",
            "minutes": minutes,
            "used": round(seconds[package] / 60) if package in seconds else None,
        })
    return sorted(apps, key=lambda a: a["label"].lower())


def parse_applied_time_limits(data: dict) -> dict:
    """Today, as Google applies it right now (GET people/{id}/appliedTimeLimits, checked
    against a real account): today's quota, minutes used and left, whether the device is
    locked now, and tonight's bedtime. Missing pieces become None."""
    applied = ((data or {}).get("appliedTimeLimits") or [{}])[0]
    usage = applied.get("currentUsageLimitEntry") or {}
    window = applied.get("currentWindowLimitEntry") or {}
    # The applied view has no supervision-mode list: the id's prefix tells school time apart.
    window_kind = _window_kind(window, {}) if window else None
    limited = usage.get("state") == "timeLimitOn"
    used_ms = applied.get("currentUsageUsedMillis")
    left_ms = applied.get("currentUsageRemainingMillis")
    return {
        "limited": limited,
        "limit_minutes": int(usage["usageQuotaMins"]) if limited and usage.get("usageQuotaMins") is not None else None,
        "used_minutes": int(used_ms) // 60000 if used_ms is not None else None,
        "remaining_minutes": int(left_ms) // 60000 if limited and left_ms is not None else None,
        "locked": bool(applied.get("isLocked")),
        "bedtime": (
            {"from": _hm(window.get("startsAt")), "to": _hm(window.get("endsAt"))}
            if window.get("state") == "timeLimitOn" and window_kind == "bedtime" else None
        ),
        "school": (
            {"from": _hm(window.get("startsAt")), "to": _hm(window.get("endsAt"))}
            if window.get("state") == "timeLimitOn" and window_kind == "school" else None
        ),
    }
