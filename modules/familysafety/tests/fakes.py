"""A fake Microsoft, at the level of its web addresses: the module's real client talks to
it, so tests cover what is sent and how the answers are read."""

import json
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

from app.services.familysafety_client import DAYS, Credentials, FamilySafetyClient
from tests.conftest import CHILD, PARENT

ALL_DAY = [{"begin": "00:00:00", "end": "1.00:00:00"}]


class FakeMicrosoft:
    def __init__(self, daily=60, intervals=None, enabled=True, platform="Windows"):
        self.platform, self.enabled = platform, enabled
        self.days = {
            d: {"allowance": daily * 60_000, "allottedIntervals": list(ALL_DAY if intervals is None else intervals)}
            for d in DAYS
        }
        self.overrides = []
        self.used_ms = 0
        self.apps, self.app_limits_on = [], True
        self.members = [
            {"id": PARENT, "role": "Admin", "isDigitalSafetyEnabled": False, "user": {"firstName": "Pat"}},
            {"id": CHILD, "role": "User", "isDigitalSafetyEnabled": True, "user": {"firstName": "Sam"}},
        ]
        self.refresh = "refresh-0"  # the only refresh token accepted
        self.access = "access-0"
        self.user_id = PARENT
        self.fail = {}  # (method, path fragment) -> [statuses], used one per call
        self.ignore_writes = False
        self.stale_reads = 0  # that many schedule reads after a write still show the old one
        self._old_days = None
        self.calls = []

    # ── helpers for tests ──

    def minutes(self, day):
        return self.days[DAYS[day]]["allowance"] // 60_000

    def set_minutes(self, day, minutes):
        self.days[DAYS[day]]["allowance"] = minutes * 60_000

    def writes(self):
        return [(m, p, b) for m, p, b, _ in self.calls if m in ("PATCH", "POST") and "token" not in p]

    def client(self, path=None, expired=False):
        expires = datetime.now(UTC) + timedelta(hours=-1 if expired else 1)
        creds = Credentials(self.refresh, self.access, expires.isoformat(), PARENT, datetime.now(UTC).isoformat())
        if path is not None:
            creds.save(path)
            return FamilySafetyClient(path, self, sleep=lambda s: None)
        return FamilySafetyClient(None, self, creds, sleep=lambda s: None)

    # ── the transport ──

    def __call__(self, method, url, body, headers):
        parsed = urlparse(url)
        path = parsed.path.removeprefix("/api")
        if parsed.netloc == "login.live.com":
            form = {k: v[0] for k, v in parse_qs(body.decode()).items()}
            self.calls.append((method, path, form, headers))
            return self._token(form)
        data = json.loads(body) if body else None
        self.calls.append((method, path, data, headers))
        for (m, fragment), statuses in self.fail.items():
            if m == method and fragment in path and statuses:
                return statuses.pop(0), b"{}"
        if headers.get("Authorization") != f'MSAuth1.0 usertoken="{self.access}", type="MSACT"':
            return 401, b""
        status, answer = self._answer(method, path, data)
        return status, json.dumps(answer).encode() if answer is not None else b""

    def _token(self, form):
        if self.fail.get(("POST", "token")):
            return self.fail[("POST", "token")].pop(0), b"oops"
        good = form["grant_type"] == "authorization_code" and form["code"] == "good-code"
        if not good and form.get("refresh_token") != self.refresh:
            return 400, b'{"error": "invalid_grant"}'
        n = int(self.refresh.rsplit("-", 1)[1]) + 1
        self.refresh, self.access = f"refresh-{n}", f"access-{n}"
        return 200, json.dumps({"access_token": self.access, "refresh_token": self.refresh,
                                "expires_in": 3600, "user_id": self.user_id}).encode()

    def _schedules(self):
        days = self.days
        if self.stale_reads and self._old_days is not None:
            self.stale_reads -= 1
            days = self._old_days
        return {"mode": "PerDeviceType", "schedules": [
            {"appliesTo": "Xbox", "enabled": True, "dailyRestrictions": {}},
            {"appliesTo": self.platform, "enabled": self.enabled, "dailyRestrictions": days},
        ]}

    def _overrides(self):
        return {"lockablePlatforms": [{"appliesTo": self.platform, "overrides": self.overrides, "devices": []}]}

    def _answer(self, method, path, data):
        if path == "/v2/roster":
            return 200, {"members": self.members}
        if re.fullmatch(rf"/v4/devicelimits/schedules/{CHILD}", path):
            if method == "GET":
                return 200, self._schedules()
            assert data["appliesTo"] == self.platform
            if not self.ignore_writes:
                self._old_days = json.loads(json.dumps(self.days))
                self.days.update(data.get("dailyRestrictions") or {})
                self.enabled = data.get("enabled", self.enabled)
            return 204, None
        if re.fullmatch(rf"/v4/devicelimits/{CHILD}/overrides", path):
            if method == "POST" and not self.ignore_writes:
                assert data["target"] == self.platform
                self.overrides = [] if data["overrideType"] == "Cancel" else [
                    {"overrideType": data["overrideType"], "validUntil": data["validUntil"]}]
            return 200, self._overrides()
        if path == f"/v4/activityreport/deviceScreenTimeUsage/{CHILD}":
            return 200, {"deviceUsageAggregates": {"totalScreenTime": self.used_ms, "dailyAverage": 0}}
        if path == f"/v4/activityReport/appUsage/{CHILD}":
            return 200, {"appActivity": self.apps}
        if path == f"/v2/AppLimits/settings/{CHILD}":
            return 200, {"enabled": self.app_limits_on}
        return 404, None
