"""Steam Web API client for Steam Families playtime (ADR-0048).

Steam publishes no API for this. Steam's own family-management UI calls the
undocumented ``IParentalService`` on ``api.steampowered.com``; message shapes
come from the community protobuf dumps (SteamDatabase/Protobufs) and were
proven in practice by **ha-steam-parental**
(github.com/nathanloehlein/ha-steam-parental, MIT), a Home Assistant
integration doing the same job. What this client takes from that prior work:

- **Sign-in by QR code, approved in the Steam mobile app** -- never a
  password. ``BeginAuthSessionViaQR`` as platform *MobileApp*, then
  ``PollAuthSessionStatus`` until the parent approves. Only a MobileApp
  refresh token (~200 days) can mint access tokens through
  ``GenerateAccessTokenForApp``; web and desktop-client ones are refused
  (EResult 15), which is why browser cookies are not used at all.
- **Protobuf on the wire** (``input_protobuf_encoded``), not JSON.
- ``playtime_days`` is indexed **Sunday = 0**; ``allowed_time_windows`` is a
  48-bit mask of half-hours from local midnight; ``allowed_daily_minutes``
  1440 means unlimited.
- A refused write comes back HTTP 200 with an empty body: only the
  ``x-eresult`` header tells (1 = OK).
- ``SetParentalSettings`` writes the child's **whole** settings and may need
  the Family PIN (field ``password``).

The credential is never logged. This module imports no settings, so
scripts/steam_spike.py can reuse it on a parent's own computer.
"""

from __future__ import annotations

import base64
import json
import logging
import struct
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services import protobuf_lite as pb
from app.services.secret_file import read_secret, write_secret

logger = logging.getLogger("uvicorn.error")

API_BASE = "https://api.steampowered.com"
# Steam tells the mobile app apart by these; MobileApp is the only platform
# whose refresh token can mint access tokens over the Web API.
MOBILE_HEADERS = {
    "User-Agent": "okhttp/4.9.2",
    "Cookie": "mobileClient=android; mobileClientVersion=777777 3.10.3",
}
PLATFORM_MOBILE_APP = 3
OS_ANDROID_UNKNOWN = -500
GAMING_DEVICE_PHONE = 528

UNLIMITED_MINUTES = 24 * 60  # Steam's own "no limit" value, and the most a day can hold
ACCESS_TOKEN_MARGIN = timedelta(minutes=10)

# (method, url, body, headers) -> (status, response headers lower-cased, body)
Transport = Callable[[str, str, bytes | None, dict[str, str]], tuple[int, dict[str, str], bytes]]


class SteamError(Exception):
    """A call failed for a reason other than a missing or expired sign-in."""


class SteamAuthError(SteamError):
    """Not signed in, the sign-in expired or was revoked, or Steam refused it."""


class QRLoginExpired(SteamError):
    """The QR code was not approved in time -- start a new one."""


# ─── Credentials ──────────────────────────────────────────────────────────────


def jwt_claims(token: str) -> dict:
    """The JWT's payload, unverified (Steam verifies; we only read sub/exp)."""
    try:
        payload = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError) as exc:
        raise SteamAuthError("The stored Steam token isn't a readable JWT.") from exc


def jwt_expiry(token: str) -> datetime:
    exp = jwt_claims(token).get("exp")
    if exp is None:
        raise SteamAuthError("The stored Steam token has no expiry date.")
    return datetime.fromtimestamp(int(exp), UTC)


@dataclass(frozen=True)
class Credentials:
    """What the QR sign-in leaves behind; stored as JSON, encrypted, on the module's volume."""

    refresh_token: str
    steamid: str
    account_name: str = ""

    @property
    def expires_at(self) -> datetime:
        return jwt_expiry(self.refresh_token)

    def save(self, path: Path) -> None:
        write_secret(path, json.dumps(asdict(self)))

    @classmethod
    def load(cls, path: Path) -> Credentials:
        if not path.exists():
            raise SteamAuthError("Not signed in to Steam yet -- open the module's /admin/login page.")
        try:
            data = json.loads(read_secret(path))
            return cls(refresh_token=data["refresh_token"], steamid=str(data["steamid"]),
                       account_name=data.get("account_name", ""))
        except (ValueError, KeyError) as exc:
            raise SteamAuthError("The stored Steam sign-in is unreadable -- sign in again.") from exc


@dataclass(frozen=True)
class QRChallenge:
    client_id: int
    request_id: bytes
    url: str  # what the QR code encodes: https://s.team/q/1/<client_id>
    interval: float


# ─── Playtime settings ────────────────────────────────────────────────────────

# ParentalSettings field numbers (webui/service_parental.proto).
S_PLAYTIME, S_TEMPORARY = 15, 16
P_APPLY, P_DAYS = 2, 15  # ParentalPlaytimeRestrictions
D_WINDOWS, D_MINUTES = 1, 2  # ParentalPlaytimeDay
T_DAY, T_EXPIRES = 1, 2  # ParentalTemporaryPlaytimeRestrictions


@dataclass(frozen=True)
class PlaytimeDay:
    windows: int | None
    minutes: int | None


@dataclass(frozen=True)
class Playtime:
    """The playtime part of one child's settings, plus the raw message so a
    write can send every other field back untouched."""

    apply: bool
    days: tuple[PlaytimeDay, ...]  # 7 entries, Sunday first
    temporary: PlaytimeDay | None
    temporary_expires: int | None  # Unix seconds
    raw: tuple[pb.Field, ...]


def _day(fields: list[pb.Field]) -> PlaytimeDay:
    return PlaytimeDay(pb.get_int(fields, D_WINDOWS), pb.get_int(fields, D_MINUTES))


def _day_fields(day: PlaytimeDay) -> list[pb.Field]:
    out = []
    if day.windows is not None:
        out.append(pb.varint(D_WINDOWS, day.windows))
    if day.minutes is not None:
        out.append(pb.varint(D_MINUTES, day.minutes))
    return out


def parse_playtime(settings: list[pb.Field]) -> Playtime:
    weekly = pb.get_message(settings, S_PLAYTIME) or []
    days = [_day(d) for d in pb.get_repeated_messages(weekly, P_DAYS)]
    days += [PlaytimeDay(None, None)] * (7 - len(days))
    temp = pb.get_message(settings, S_TEMPORARY)
    temp_day = pb.get_message(temp, T_DAY) if temp else None
    return Playtime(
        apply=bool(pb.get_int(weekly, P_APPLY, 0)),
        days=tuple(days[:7]),
        temporary=_day(temp_day) if temp_day is not None else None,
        temporary_expires=pb.get_int(temp, T_EXPIRES) if temp else None,
        raw=tuple(settings),
    )


def steam_weekday(day: datetime) -> int:
    """Index into playtime_days: Sunday = 0 (Valve uses moment's day()),
    confirmed by ha-steam-parental. Python's weekday() is Monday = 0."""
    return (day.weekday() + 1) % 7


@dataclass(frozen=True)
class DayLimit:
    """Today's effective limit. ``minutes`` None = no limit today (nothing to
    raise). ``temporary`` = it comes from a one-day override still running."""

    minutes: int | None
    windows: int | None
    temporary: bool


def _limited(minutes: int | None) -> int | None:
    return None if minutes is None or minutes >= UNLIMITED_MINUTES else minutes


def today_limit(playtime: Playtime, now_local: datetime) -> DayLimit:
    if playtime.temporary is not None and (playtime.temporary_expires or 0) > now_local.timestamp():
        return DayLimit(_limited(playtime.temporary.minutes), playtime.temporary.windows, temporary=True)
    if not playtime.apply:
        return DayLimit(None, None, temporary=False)
    day = playtime.days[steam_weekday(now_local)]
    return DayLimit(_limited(day.minutes), day.windows, temporary=False)


def with_temporary(playtime: Playtime, minutes: int, windows: int | None, expires: datetime) -> list[pb.Field]:
    """The settings with a one-day override set; every other field as Steam sent it."""
    temp = [pb.message(T_DAY, _day_fields(PlaytimeDay(windows, minutes))), pb.varint(T_EXPIRES, int(expires.timestamp()))]
    return pb.replace(list(playtime.raw), S_TEMPORARY, [pb.message(S_TEMPORARY, temp)])


def with_weekly_day(playtime: Playtime, index: int, minutes: int) -> list[pb.Field]:
    """The settings with one weekday's cap changed (windows kept); everything else untouched."""
    weekly = pb.get_message(list(playtime.raw), S_PLAYTIME) or [pb.varint(P_APPLY, 1)]
    day_fields = [f for f in weekly if f.number == P_DAYS]
    while len(day_fields) < 7:
        day_fields.append(pb.message(P_DAYS, []))
    old = _day(pb.decode(bytes(day_fields[index].value)))
    day_fields[index] = pb.message(P_DAYS, _day_fields(PlaytimeDay(old.windows, minutes)))
    others = [f for f in weekly if f.number != P_DAYS]
    return pb.replace(list(playtime.raw), S_PLAYTIME, [pb.message(S_PLAYTIME, others + day_fields)])


def next_midnight(tz_name: str, now: datetime | None = None) -> datetime:
    """Tomorrow 00:00 local, aware -- the kiosk's "valid until the end of the day"."""
    tz = ZoneInfo(tz_name)
    now_local = (now or datetime.now(UTC)).astimezone(tz)
    tomorrow = (now_local + timedelta(days=1)).date()
    return datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=tz)


# ─── HTTP ─────────────────────────────────────────────────────────────────────


def _urllib_transport(method: str, url: str, body: bytes | None, headers: dict[str, str]):
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read()
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in (err.headers or {}).items()}, err.read()


# Derived access tokens, shared by every client: {refresh token: (access token, expiry)}.
_access_cache: dict[str, tuple[str, datetime]] = {}
_access_lock = threading.Lock()


class SteamClient:
    """Cheap to create: the credentials file is read on every call, so a new
    sign-in takes effect at once; access tokens are cached at module level."""

    def __init__(self, credentials_file: Path, transport: Transport | None = None) -> None:
        self.credentials_file = credentials_file
        self._transport = transport or _urllib_transport

    # ── raw call ──

    def _call(
        self,
        http_method: str,
        interface: str,
        name: str,
        request: list[pb.Field] | None = None,
        *,
        params: dict[str, str] | None = None,
        auth: bool = True,
        json_response: bool = False,
    ) -> bytes | dict:
        query = dict(params or {})
        if auth:
            query["access_token"] = self._access_token()
        if json_response:
            query["format"] = "json"
        body = None
        headers = {**MOBILE_HEADERS, "Accept": "application/json" if json_response else "application/x-protobuf"}
        if request is not None:
            encoded = base64.b64encode(pb.encode(request)).decode("ascii")
            if http_method == "GET":
                query["input_protobuf_encoded"] = encoded
            else:
                body = urllib.parse.urlencode({"input_protobuf_encoded": encoded}).encode("ascii")
                headers["Content-Type"] = "application/x-www-form-urlencoded"
        url = f"{API_BASE}/{interface}/{name}/v1/"
        if query:
            url += "?" + urllib.parse.urlencode(query)
        logger.debug("-> %s %s.%s", http_method, interface, name)
        status, resp_headers, raw = self._transport(http_method, url, body, headers)
        eresult = resp_headers.get("x-eresult")
        if status in (401, 403):
            raise SteamAuthError(f"Steam refused the sign-in (HTTP {status}) on {interface}.{name}.")
        if status != 200:
            raise SteamError(f"{interface}.{name} failed (HTTP {status}, EResult {eresult}).")
        if eresult not in (None, "1"):
            raise SteamError(f"{interface}.{name} was refused (EResult {eresult}){_eresult_hint(eresult)}.")
        if json_response:
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except ValueError as exc:
                raise SteamError(f"{interface}.{name} returned something that isn't JSON.") from exc
            return payload.get("response", payload) if isinstance(payload, dict) else {}
        return raw

    # ── sign-in (QR, approved in the Steam mobile app) ──

    def begin_qr_login(self, device_name: str = "Kids-TaDa") -> QRChallenge:
        details = [
            pb.string(1, device_name),
            pb.varint(2, PLATFORM_MOBILE_APP),
            pb.varint(3, OS_ANDROID_UNKNOWN),
            pb.varint(4, GAMING_DEVICE_PHONE),
        ]
        raw = self._call("POST", "IAuthenticationService", "BeginAuthSessionViaQR", [
            pb.string(1, device_name),
            pb.varint(2, PLATFORM_MOBILE_APP),
            pb.message(3, details),
            pb.string(4, "Mobile"),
        ], auth=False)
        fields = pb.decode(raw)
        client_id = pb.get_int(fields, 1)
        url = pb.get_str(fields, 2)
        if not client_id or not url:
            raise SteamError("Steam did not start a QR sign-in.")
        interval_field = pb.first(fields, 4)
        interval = 5.0
        if interval_field is not None and interval_field.wire_type == pb.FIXED32:
            interval = struct.unpack("<f", struct.pack("<I", int(interval_field.value)))[0] or 5.0
        return QRChallenge(client_id, pb.get_bytes(fields, 3) or b"", url, interval)

    def poll_qr_login(self, challenge: QRChallenge) -> tuple[Credentials | None, QRChallenge]:
        """(None, challenge) while the parent hasn't approved yet; (Credentials, challenge)
        once they have. Steam may rotate the challenge while waiting -- the returned
        challenge is then a new one, whose ``url`` the QR code must show from now on."""
        try:
            raw = self._call("POST", "IAuthenticationService", "PollAuthSessionStatus", [
                pb.varint(1, challenge.client_id),
                pb.string(2, challenge.request_id),
            ], auth=False)
        except SteamError as exc:
            # An expired challenge: HTTP 500 ("Transport error 2") or EResult 27 (Expired).
            if "HTTP 500" in str(exc) or "EResult 27" in str(exc):
                raise QRLoginExpired("The QR code expired before it was approved.") from exc
            raise
        fields = pb.decode(raw)
        new_client_id = pb.get_int(fields, 1)
        new_url = pb.get_str(fields, 2)
        if new_client_id and new_client_id != challenge.client_id:
            challenge = QRChallenge(
                new_client_id, challenge.request_id, new_url or f"https://s.team/q/1/{new_client_id}",
                challenge.interval,
            )
        refresh = pb.get_str(fields, 3)
        if not refresh:
            return None, challenge
        steamid = str(jwt_claims(refresh).get("sub", ""))
        creds = Credentials(refresh_token=refresh, steamid=steamid, account_name=pb.get_str(fields, 6) or "")
        return creds, challenge

    def check_parent(self, creds: Credentials, child_steamids: list[str]) -> str | None:
        """Why `creds` must NOT be kept, or None if it's a parent's. Run on every new
        QR sign-in, before it's saved: the QR code can be shown where a child can scan it
        (the kiosk), and a child approving it with their own Steam app must not replace
        the parent's sign-in. Reads the family with the new sign-in itself: its account
        must be an adult (role 1) of the Steam Family that holds every configured child."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pending.json"
            creds.save(path)
            try:
                family = SteamClient(path, transport=self._transport).get_family()
            except SteamError as exc:
                return f"could not read the Steam Family with that sign-in ({exc})"
        members = {
            str(m.get("steamid")): str(m.get("role"))
            for m in (family.get("family_group") or {}).get("members") or []
        }
        if members.get(creds.steamid) != "1":
            return "this account is not an adult of a Steam Family"
        if any(steamid not in members for steamid in child_steamids):
            return "this Steam Family does not hold the configured children"
        return None

    # ── tokens ──

    def credentials(self) -> Credentials:
        creds = Credentials.load(self.credentials_file)
        if creds.expires_at <= datetime.now(UTC):
            raise SteamAuthError(f"The Steam sign-in expired on {creds.expires_at:%Y-%m-%d}. Sign in again.")
        return creds

    def _access_token(self) -> str:
        creds = self.credentials()
        with _access_lock:
            cached = _access_cache.get(creds.refresh_token)
            if cached and cached[1] - ACCESS_TOKEN_MARGIN > datetime.now(UTC):
                return cached[0]
            try:
                raw = self._call("POST", "IAuthenticationService", "GenerateAccessTokenForApp", [
                    pb.string(1, creds.refresh_token),
                    pb.fixed64(2, int(creds.steamid)),
                ], auth=False)
            except SteamAuthError:
                raise  # already the right kind
            except SteamError as exc:
                raise SteamAuthError(f"Steam would not renew the sign-in ({exc}). Sign in again.") from exc
            access = pb.get_str(pb.decode(raw), 1)
            if not access:
                raise SteamAuthError("Steam would not renew the sign-in. Sign in again.")
            _access_cache[creds.refresh_token] = (access, jwt_expiry(access))
            return access

    # ── reads ──

    def health_check(self) -> bool:
        self.get_family()
        return True

    def get_family(self) -> dict:
        """The signed-in account's Steam Family: id, name, members (steamid, role)."""
        # GET: Steam answers a POST here with HTTP 405 (seen in the spike).
        return self._call(
            "GET", "IFamilyGroupsService", "GetFamilyGroupForUser",
            params={"include_family_group_response": "1"}, json_response=True,
        )

    def get_playtime(self, steamid: str) -> Playtime:
        raw = self._call("GET", "IParentalService", "GetParentalSettings", [pb.fixed64(10, int(steamid))])
        settings = pb.get_message(pb.decode(raw), 1)
        if settings is None:
            raise SteamError(f"No parental settings for {steamid} -- is it a child of this Steam Family?")
        return parse_playtime(settings)

    def get_playtime_totals(self) -> dict[str, int]:
        """The same as get_playtime_games, summed over every game."""
        return {steamid: sum(games.values()) for steamid, games in self.get_playtime_games().items()}

    def get_playtime_games(self) -> dict[str, dict[int, int]]:
        """Seconds played per member of the signed-in account's Steam Family and per game -- a
        running total since each game was first played. Steam has no "played today" figure:
        the module records these totals at the start of each day and subtracts (an estimate;
        Steam may report play with a delay)."""
        group = self.get_family().get("family_groupid")
        if not group:
            raise SteamError("This account has no Steam Family.")
        # POST: Steam answers a GET to GetPlaytimeSummary with HTTP 405 (seen live).
        raw = self._call("POST", "IFamilyGroupsService", "GetPlaytimeSummary", [pb.fixed64(1, int(group))])
        totals: dict[str, dict[int, int]] = {}
        for f in pb.decode(raw):
            if f.number == 1:  # entries: steamid (1), appid (2), first (3), latest (4), seconds (5)
                entry = pb.decode(bytes(f.value))
                games = totals.setdefault(str(pb.get_int(entry, 1)), {})
                appid = pb.get_int(entry, 2, 0) or 0
                games[appid] = games.get(appid, 0) + (pb.get_int(entry, 5, 0) or 0)
        return totals

    # ── writes ──

    def set_settings(self, steamid: str, settings: list[pb.Field], pin: str | None = None) -> None:
        request = [pb.message(2, settings), pb.fixed64(10, int(steamid))]
        if pin:
            request.insert(0, pb.string(1, pin))
        self._call("POST", "IParentalService", "SetParentalSettings", request)


def _eresult_hint(eresult: str | None) -> str:
    return {
        "27": " -- expired",
        "42": " -- no match (e.g. ApprovePlaytime without a real request)",
        "15": " -- access denied: not an adult of this child's family, or the Family PIN is needed/wrong",
        "8": " -- invalid parameter",
        "2": " -- generic failure",
    }.get(eresult or "", "")


# ─── Allowed hours (what Steam's Playtime Limits page shows per day) ─────────

ALL_DAY_MASK = (1 << 48) - 1  # bit N = the half hour starting N*30 min after local midnight


def hours_from_mask(mask: int | None) -> dict:
    """Steam's own words: 0 = "None" (no allowed hours, the child can't play that day),
    all 48 bits = "All day", else one or more ranges. Confirmed against Steam's page."""
    if mask is None or mask == ALL_DAY_MASK:
        return {"mode": "all"}
    if mask == 0:
        return {"mode": "none"}
    ranges, start = [], None
    for slot in range(49):
        on = slot < 48 and bool(mask >> slot & 1)
        if on and start is None:
            start = slot
        elif not on and start is not None:
            ranges.append((start, slot))
            start = None
    if len(ranges) == 1:
        return {"mode": "range", "from": _slot_time(ranges[0][0]), "to": _slot_time(ranges[0][1])}
    return {"mode": "custom", "ranges": [[_slot_time(a), _slot_time(b)] for a, b in ranges]}


def mask_from_hours(hours: dict) -> int:
    mode = hours.get("mode")
    if mode == "all":
        return ALL_DAY_MASK
    if mode == "none":
        return 0
    if mode == "range":
        start, end = _time_slot(hours["from"]), _time_slot(hours["to"])
        if not 0 <= start < end <= 48:
            raise ValueError(f"'from' must be before 'to' ({hours['from']} → {hours['to']}).")
        return sum(1 << s for s in range(start, end))
    raise ValueError(f"Unknown hours mode {mode!r} (all, none, range).")


def _slot_time(slot: int) -> str:
    return f"{slot // 2:02d}:{slot % 2 * 30:02d}"


def _time_slot(text: str) -> int:
    try:
        h, m = (int(x) for x in str(text).split(":"))
    except ValueError as exc:
        raise ValueError(f"Not a time: {text!r} (HH:MM).") from exc
    if m not in (0, 30) or not 0 <= h <= 24 or (h == 24 and m):
        raise ValueError(f"Times go by half hours, 00:00 to 24:00 (got {text!r}).")
    return h * 2 + m // 30


def with_weekly(playtime: Playtime, apply: bool, days: list[PlaytimeDay]) -> list[pb.Field]:
    """The settings with the whole weekly schedule replaced (7 days, Sunday first) and
    limits on/off; every other field -- in the schedule and around it -- untouched."""
    if len(days) != 7:
        raise ValueError("A week has 7 days.")
    weekly = pb.get_message(list(playtime.raw), S_PLAYTIME) or []
    others = [f for f in weekly if f.number not in (P_APPLY, P_DAYS)]
    new = [pb.varint(P_APPLY, 1 if apply else 0), *others, *(pb.message(P_DAYS, _day_fields(d)) for d in days)]
    return pb.replace(list(playtime.raw), S_PLAYTIME, [pb.message(S_PLAYTIME, new)])


def without_temporary(playtime: Playtime, now: datetime) -> list[pb.Field]:
    """Ends today's one-day override at once: the same override, expired now."""
    if playtime.temporary is None:
        return list(playtime.raw)
    return with_temporary(playtime, playtime.temporary.minutes or 0, playtime.temporary.windows, now)
