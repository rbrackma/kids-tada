"""Client for the service behind Microsoft's Family Safety phone app (ADR-0066).

Microsoft publishes no API for Family Safety. The addresses, headers and message
shapes below come from reading two MIT community projects:

- **pyfamilysafety** (github.com/pantherale0/pyfamilysafety): the sign-in and the
  mobile endpoints;
- **HAFamilySafety** (github.com/noiwid/HAFamilySafety): the ``/v4/devicelimits``
  schedule and override calls, and what breaks in practice.

What this client relies on:

- **OAuth on Microsoft's own page.** The parent copies the address of the blank page
  they land on; it holds a one-use code. The token only opens Family Safety.
- **The refresh token is replaced at each refresh.** The new one is saved before
  anything else is done with the answer, and only one refresh runs at a time.
- **A write is judged by reading it back**, a few times: a read can lag behind.
- The platform is called "Windows" or "Desktop" depending on the account, so its name
  is always taken from what Microsoft answered, never assumed.

The sign-in is never logged. This module imports no settings, so
scripts/familysafety_spike.py can reuse it on a parent's own computer.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.services.secret_file import read_secret, write_secret

logger = logging.getLogger("uvicorn.error")

API_BASE = "https://mobileaggregator.family.microsoft.com/api"
AUTHORIZE_URL = "https://login.live.com/oauth20_authorize.srf"
TOKEN_URL = "https://login.live.com/oauth20_token.srf"
REDIRECT_URL = "https://login.live.com/oauth20_desktop.srf"
CLIENT_ID = "000000000004893A"  # the Family Safety app's own public id, not a secret
SCOPE = "service::familymobile.microsoft.com::MBI_SSL"
APP_HEADERS = {
    "User-Agent": "Family Safety-prod/(v 2.0.6.1139) Android/33 google/Pixel 4 XL",
    "X-Requested-With": "com.microsoft.familysafety",
    "Accept": "application/json",
}

DAY_MINUTES = 24 * 60
DAYS = ("sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday")
_WINDOWS_NAMES = ("windows", "desktop")
ACCESS_TOKEN_MARGIN = timedelta(minutes=5)
_TIMEOUT_SECONDS = 8.0
READBACK_DELAYS = (0.0, 1.0, 2.0)

# (method, url, body, headers) -> (status, body)
Transport = Callable[[str, str, bytes | None, dict[str, str]], tuple[int, bytes]]

# One refresh at a time in the whole process: two would each use up the other's token.
_token_lock = threading.Lock()


class FamilySafetyError(Exception):
    """A call failed for a reason other than a missing or refused sign-in."""


class FamilySafetyAuthError(FamilySafetyError):
    """Not signed in, or Microsoft no longer accepts the sign-in."""


class FamilySafetyNotShown(FamilySafetyError):
    """Microsoft said yes to a change, but reading it back shows the old value."""


class FamilySafetyRefused(FamilySafetyError):
    """The sign-in works, but this account may not manage this child."""


# ─── Sign-in ──────────────────────────────────────────────────────────────────


@dataclass
class Credentials:
    refresh_token: str = field(repr=False)
    access_token: str = field(default="", repr=False)
    expires_at: str = ""  # ISO, UTC: when the access token runs out
    user_id: str = ""
    signed_in_at: str = ""

    @classmethod
    def load(cls, path: Path) -> Credentials:
        try:
            data = json.loads(read_secret(path))
            return cls(**{k: str(v) for k, v in data.items() if k in cls.__dataclass_fields__})
        except FileNotFoundError as exc:
            raise FamilySafetyAuthError("Not signed in to Microsoft yet.") from exc
        except (ValueError, TypeError, AttributeError) as exc:
            raise FamilySafetyAuthError("The saved Microsoft sign-in can't be read.") from exc

    def save(self, path: Path) -> None:
        """Microsoft gives a new token at each use, and the old one stops working: a renewal is
        always kept, a first sign-in only when it can be encrypted."""
        write_secret(path, json.dumps(asdict(self)), renewal=True)

    def usable(self, now: datetime) -> bool:
        if not self.access_token or not self.expires_at:
            return False
        return datetime.fromisoformat(self.expires_at) - ACCESS_TOKEN_MARGIN > now


def authorize_url() -> str:
    """Microsoft's own sign-in page, as the Family Safety app opens it."""
    return f"{AUTHORIZE_URL}?" + urllib.parse.urlencode({
        "cobrandid": "b5d15d4b-695a-4cd5-93c6-13f551b310df",
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URL,
        "response_mode": "query",
        "scope": SCOPE,
        "lw": "1",
        "fl": "easi2",
    })


def code_from_address(text: str) -> str:
    """The one-use code in the address the parent pasted."""
    parsed = urllib.parse.urlparse(text.strip())
    if parsed.scheme != "https" or parsed.netloc != "login.live.com":
        raise ValueError("This isn't the address of Microsoft's blank page (https://login.live.com/…).")
    code = urllib.parse.parse_qs(parsed.query).get("code", [""])[0]
    if not code:
        raise ValueError("This address has no code in it. Copy it after signing in, on the blank page.")
    return code


# ─── What Microsoft answers, made simple ──────────────────────────────────────


@dataclass(frozen=True)
class DayLimit:
    """One weekday: minutes allowed (0 to 1440, 1440 = no limit) and allowed hours, as
    (from, to) in minutes since midnight."""

    minutes: int
    hours: tuple[tuple[int, int], ...]
    raw_hours: tuple[dict, ...] = field(default=(), compare=False)  # sent back untouched

    def usable_after(self, minute: int) -> int:
        """Allowed minutes on the clock from `minute` to midnight."""
        return sum(max(0, end - max(start, minute)) for start, end in self.hours)


@dataclass(frozen=True)
class Schedule:
    applies_to: str  # "Windows" or "Desktop", as Microsoft calls it
    mode: str
    enabled: bool
    days: tuple[DayLimit, ...]  # 7, Sunday first


@dataclass(frozen=True)
class Override:
    """What is running right now on top of the schedule."""

    target: str
    locked: bool = False  # a parent locked Windows
    allowed_until: datetime | None = None  # extra time running until then


def parse_time(value: object) -> int:
    """Minutes since midnight. Midnight at the end of the day is "1.00:00:00"."""
    text = str(value).strip()
    days = 0
    if "." in text.split(":")[0]:
        day_part, text = text.split(".", 1)
        days = int(day_part)
    parts = [int(float(p)) for p in text.split(":")]
    return min(DAY_MINUTES, days * DAY_MINUTES + parts[0] * 60 + (parts[1] if len(parts) > 1 else 0))


def format_time(minute: int) -> str:
    return "1.00:00:00" if minute >= DAY_MINUTES else f"{minute // 60:02d}:{minute % 60:02d}:00"


def _parse_day(raw: dict) -> DayLimit:
    intervals = tuple(i for i in raw.get("allottedIntervals") or [] if isinstance(i, dict))
    hours = []
    for interval in intervals:
        start, end = parse_time(interval.get("begin", "0:0")), parse_time(interval.get("end", "0:0"))
        hours.append((start, end if end > start else DAY_MINUTES))  # "to 00:00" = to midnight
    return DayLimit(
        minutes=min(DAY_MINUTES, int(raw.get("allowance") or 0) // 60_000),
        hours=tuple(sorted(hours)), raw_hours=intervals,
    )


def parse_schedule(payload: object) -> Schedule:
    schedules = payload.get("schedules") if isinstance(payload, dict) else None
    found = next(
        (s for s in schedules or [] if isinstance(s, dict)
         and str(s.get("appliesTo")).lower() in _WINDOWS_NAMES),
        None,
    )
    if found is None:
        raise FamilySafetyError("Microsoft shows no Windows schedule for this child.")
    daily = {str(k).lower(): v for k, v in (found.get("dailyRestrictions") or {}).items()}
    if any(not isinstance(daily.get(day), dict) for day in DAYS):
        raise FamilySafetyError("Microsoft's Windows schedule doesn't list the 7 days.")
    try:
        days = tuple(_parse_day(daily[day]) for day in DAYS)
    except (TypeError, ValueError) as exc:
        raise FamilySafetyError(f"Microsoft's Windows schedule can't be read: {exc}") from exc
    return Schedule(
        applies_to=str(found["appliesTo"]), mode=str(payload.get("mode") or "PerDeviceType"),
        enabled=bool(found.get("enabled")), days=days,
    )


def _parse_moment(value: object) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def parse_override(payload: object, now: datetime) -> Override:
    platforms = payload.get("lockablePlatforms") if isinstance(payload, dict) else None
    if not isinstance(platforms, list):
        # Never read as "not locked": that would let a reward through a parent's lock.
        raise FamilySafetyError("Microsoft didn't say whether Windows is locked.")
    entry = next(
        (p for p in platforms if isinstance(p, dict) and str(p.get("appliesTo")).lower() in _WINDOWS_NAMES),
        None,
    )
    if entry is None:
        raise FamilySafetyError("Microsoft lists no Windows device for this child.")
    locked, allowed_until = False, None
    for item in entry.get("overrides") or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("overrideType") or "").lower()
        until = _parse_moment(item.get("validUntil"))
        if until is not None and until <= now:
            continue
        if kind == "allowuntil":
            allowed_until = until
        elif kind and kind != "cancel":  # BlockUntil, or a kind we don't know: play safe
            locked = True
    return Override(target=str(entry["appliesTo"]), locked=locked, allowed_until=allowed_until)


# ─── The client ───────────────────────────────────────────────────────────────


def _urllib_transport(method: str, url: str, body: bytes | None, headers: dict[str, str]) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        raise FamilySafetyError(f"Microsoft can't be reached ({type(exc).__name__}).") from exc


class FamilySafetyClient:
    """`path` is where the sign-in is kept. With `credentials` instead, it stays in memory:
    a sign-in being checked, not accepted yet."""

    def __init__(
        self, path: Path | None = None, transport: Transport | None = None,
        credentials: Credentials | None = None, sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._path = path
        self._memory = credentials
        self._transport = transport or _urllib_transport
        self._sleep = sleep

    # ── tokens ──

    def credentials(self) -> Credentials:
        if self._memory is not None:
            return self._memory
        if self._path is None:
            raise FamilySafetyAuthError("Not signed in to Microsoft yet.")
        return Credentials.load(self._path)

    def _store(self, creds: Credentials) -> None:
        if self._path is not None:
            creds.save(self._path)
        else:
            self._memory = creds

    def _token_request(self, form: dict[str, str]) -> dict:
        body = urllib.parse.urlencode({"client_id": CLIENT_ID, "scope": SCOPE, **form}).encode()
        status, raw = self._transport(
            "POST", TOKEN_URL, body, {"Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            answer = json.loads(raw)
        except ValueError:
            answer = {}
        if not isinstance(answer, dict):
            answer = {}
        error = answer.get("error")
        if status in (400, 401) and error and error not in ("temporarily_unavailable", "server_error"):
            raise FamilySafetyAuthError(f"Microsoft refused the sign-in ({error}).")
        if status != 200 or not answer.get("access_token") or not answer.get("refresh_token"):
            raise FamilySafetyError(f"Microsoft's sign-in service answered HTTP {status}.")
        return answer

    @staticmethod
    def _from_answer(answer: dict, now: datetime, signed_in_at: str) -> Credentials:
        try:
            lifetime = int(answer.get("expires_in") or 0)
        except (TypeError, ValueError):
            lifetime = 0
        return Credentials(
            refresh_token=str(answer["refresh_token"]), access_token=str(answer["access_token"]),
            expires_at=(now + timedelta(seconds=lifetime)).isoformat(),
            user_id=str(answer.get("user_id") or ""), signed_in_at=signed_in_at,
        )

    def exchange_code(self, code: str) -> Credentials:
        """Turns the pasted one-use code into a sign-in. Saves nothing: the caller checks
        whose account it is first."""
        now = datetime.now(UTC)
        answer = self._token_request(
            {"code": code, "grant_type": "authorization_code", "redirect_uri": REDIRECT_URL}
        )
        return self._from_answer(answer, now, now.isoformat())

    def _access_token(self, refused: str | None = None) -> str:
        """A usable access token, refreshing when needed. `refused`: the one Microsoft just
        turned down, so it isn't handed out again."""
        with _token_lock:
            creds = self.credentials()
            now = datetime.now(UTC)
            if creds.usable(now) and creds.access_token != refused:
                return creds.access_token
            answer = self._token_request(
                {"refresh_token": creds.refresh_token, "grant_type": "refresh_token"}
            )
            new = self._from_answer(answer, now, creds.signed_in_at)
            new.user_id = new.user_id or creds.user_id
            self._store(new)  # first: the old refresh token may already be dead
            return new.access_token

    # ── calls ──

    def _request(self, method: str, path: str, *, platform: str | None = None,
                 params: dict[str, str] | None = None, body: dict | None = None) -> object:
        url = f"{API_BASE}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
        headers = dict(APP_HEADERS)
        if platform:
            headers["Plat-Info"] = platform
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"

        token = self._access_token()
        # One more try for a read that fails on Microsoft's side; never for a write.
        for attempt in range(2):
            headers["Authorization"] = f'MSAuth1.0 usertoken="{token}", type="MSACT"'
            status, raw = self._transport(method, url, data, headers)
            if attempt == 0 and status == 401:
                token = self._access_token(refused=token)
                continue
            if attempt == 0 and status >= 500 and method == "GET":
                continue
            break
        if status == 401:
            raise FamilySafetyAuthError("Microsoft no longer accepts the sign-in.")
        if status == 403:
            raise FamilySafetyRefused("Microsoft refused: this account may not manage this child.")
        if not 200 <= status < 300:
            raise FamilySafetyError(f"Family Safety answered HTTP {status}.")
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise FamilySafetyError("Family Safety answered something that isn't data.") from exc

    def get_members(self) -> list[dict]:
        """The family: [{id, first_name, role, supervised}]."""
        answer = self._request("GET", "/v2/roster")
        members = answer.get("members") if isinstance(answer, dict) else None
        if not isinstance(members, list):
            raise FamilySafetyError("Microsoft didn't list the family.")
        return [
            {
                "id": str(m.get("id")),
                "first_name": str((m.get("user") or {}).get("firstName") or ""),
                "role": str(m.get("role") or ""),
                "supervised": bool(m.get("isDigitalSafetyEnabled")),
            }
            for m in members if isinstance(m, dict)
        ]

    def health_check(self) -> None:
        self.get_members()

    def check_parent(self, creds: Credentials, member_ids: list[str]) -> str | None:
        """Why this sign-in must not be kept, or None. It has to see every configured
        child, be able to read their limits, and not be one of them."""
        members = {m["id"]: m for m in self.get_members()}
        if creds.user_id and creds.user_id in member_ids:
            return "This is a child's account."
        own = members.get(creds.user_id)
        if own and own["supervised"]:
            return "This account is supervised itself: a child's account."
        missing = [m for m in member_ids if m not in members]
        if missing or not members:
            return "This account's family doesn't contain the configured children."
        for member_id in member_ids:
            try:
                self.get_schedule(member_id)
            except FamilySafetyAuthError:
                raise
            except FamilySafetyRefused:
                return "This account may not manage the configured children."
            except FamilySafetyError as exc:
                # A child without a Windows PC yet, or a passing error: not a verdict.
                logger.warning("Checking a sign-in: a child's limits can't be read (%s)", exc)
        return None

    def get_schedule(self, member_id: str, now: datetime | None = None) -> Schedule:
        return parse_schedule(self._request(
            "GET", f"/v4/devicelimits/schedules/{member_id}", platform="Windows",
            params={"culture": "en-us", "time": _stamp(now)},
        ))

    def _patch_schedule(self, member_id: str, schedule: Schedule, change: dict, now: datetime | None) -> None:
        self._request(
            "PATCH", f"/v4/devicelimits/schedules/{member_id}", platform="Windows",
            body={**change, "appliesTo": schedule.applies_to, "culture": "en-us",
                  "mode": schedule.mode, "time": _stamp(now)},
        )

    def _read_back(self, read: Callable[[], object], good: Callable[[object], bool]) -> bool:
        for delay in READBACK_DELAYS:
            if delay:
                self._sleep(delay)
            if good(read()):
                return True
        return False

    def set_day(self, member_id: str, schedule: Schedule, day: int, minutes: int,
                hours: tuple[tuple[int, int], ...] | None = None, now: datetime | None = None) -> None:
        """Writes one weekday (0 = Sunday) and checks Microsoft shows it. `hours` None keeps
        the day's own, exactly as Microsoft sent them."""
        self.set_days(member_id, schedule, {day: (minutes, hours)}, now)

    def set_days(self, member_id: str, schedule: Schedule,
                 days: dict[int, tuple[int, tuple[tuple[int, int], ...] | None]],
                 now: datetime | None = None) -> None:
        change, expected = {}, {}
        for index, (minutes, hours) in days.items():
            current = schedule.days[index]
            raw = list(current.raw_hours) if hours is None else [
                {"begin": format_time(a), "end": format_time(b)} for a, b in hours
            ]
            change[DAYS[index]] = {"allowance": minutes * 60_000, "allottedIntervals": raw}
            expected[index] = (minutes, current.hours if hours is None else tuple(sorted(hours)))
        self._patch_schedule(member_id, schedule, {"dailyRestrictions": change}, now)

        def applied(after: Schedule) -> bool:
            return all((after.days[i].minutes, after.days[i].hours) == want for i, want in expected.items())

        if not self._read_back(lambda: self.get_schedule(member_id, now), applied):
            raise FamilySafetyNotShown("Microsoft accepted the new limit but doesn't show it.")

    def set_enabled(self, member_id: str, schedule: Schedule, enabled: bool, now: datetime | None = None) -> None:
        self._patch_schedule(member_id, schedule, {"enabled": enabled}, now)
        if not self._read_back(lambda: self.get_schedule(member_id, now), lambda s: s.enabled == enabled):
            raise FamilySafetyNotShown("Microsoft accepted the change but doesn't show it.")

    def get_override(self, member_id: str, now: datetime | None = None) -> Override:
        answer = self._request("GET", f"/v4/devicelimits/{member_id}/overrides", platform="ALL")
        return parse_override(answer, now or datetime.now(UTC))

    def allow_until(self, member_id: str, target: str, until: datetime, now: datetime | None = None) -> None:
        """Unlocks Windows until `until`, past the day's limit. Replaces whatever override is
        running, a parent's lock included: the caller decides whether that is right."""
        self._write_override(member_id, target, "AllowUntil", until, now)

    def cancel_override(self, member_id: str, target: str, now: datetime | None = None) -> None:
        self._write_override(member_id, target, "Cancel", now or datetime.now(UTC), now)

    def _write_override(self, member_id: str, target: str, kind: str, until: datetime, now: datetime | None) -> None:
        now = now or datetime.now(UTC)
        until = until.astimezone(UTC).replace(microsecond=0)
        answer = self._request(
            "POST", f"/v4/devicelimits/{member_id}/overrides", platform="ALL",
            body={"target": target, "overrideType": kind,
                  "validUntil": until.strftime("%Y-%m-%dT%H:%M:%S.000%z"), "culture": "en-us"},
        )

        def applied(state: Override) -> bool:
            if state.locked:
                return False
            if kind == "Cancel":
                return state.allowed_until is None
            return state.allowed_until is not None and abs(state.allowed_until - until) < timedelta(minutes=1)

        # The write answers with the whole document, fresher than a read right after it.
        try:
            if applied(parse_override(answer, now)):
                return
        except FamilySafetyError:
            pass
        if not self._read_back(lambda: self.get_override(member_id, now), applied):
            raise FamilySafetyNotShown("Microsoft accepted the extra time but doesn't show it.")

    def get_app_report(self, member_id: str) -> object:
        """Every Windows app with its rule, used or not. Six days: Microsoft refuses 7 and more."""
        end = datetime.now(UTC)
        stamp = "%Y-%m-%dT%H:%M:%SZ"
        return self._request(
            "GET", f"/v4/activityReport/appUsage/{member_id}", platform="Windows",
            params={"beginTime": (end - timedelta(days=6)).strftime(stamp), "endTime": end.strftime(stamp)},
        )

    def get_app_usage(self, member_id: str, start: datetime, end: datetime) -> object:
        """The same report between two local moments: what each app was used for then, in milliseconds."""
        stamp = "%Y-%m-%dT%H:%M:%S%z"
        return self._request(
            "GET", f"/v4/activityReport/appUsage/{member_id}", platform="Windows",
            params={"beginTime": start.strftime(stamp), "endTime": end.strftime(stamp)},
        )

    def get_app_limits_on(self, member_id: str) -> bool | None:
        """Whether Family Safety applies the apps' limits at all. None when it doesn't say."""
        answer = self._request("GET", f"/v2/AppLimits/settings/{member_id}", platform="Windows")
        enabled = answer.get("enabled") if isinstance(answer, dict) else None
        return enabled if isinstance(enabled, bool) else None

    def get_used_minutes(self, member_id: str, start: datetime, end: datetime) -> int:
        """Minutes used on the child's Windows devices between two local moments."""
        stamp = "%Y-%m-%dT%H:%M:%S%z"
        answer = self._request(
            "GET", f"/v4/activityreport/deviceScreenTimeUsage/{member_id}", platform="Windows",
            params={"beginTime": start.strftime(stamp), "endTime": end.strftime(stamp), "topDeviceCount": "4"},
        )
        total = ((answer or {}).get("deviceUsageAggregates") or {}).get("totalScreenTime") \
            if isinstance(answer, dict) else None
        if not isinstance(total, (int, float)):
            raise FamilySafetyError("Microsoft gave no usage figure.")
        return int(total) // 60_000


def _stamp(now: datetime | None) -> str:
    """The household's local time with its offset: Microsoft uses it to know the day."""
    return (now or datetime.now().astimezone()).isoformat(timespec="seconds")
