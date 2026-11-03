#!/usr/bin/env python3
"""Family Link — write spike (ADR-0046 step 2, questions 1 and 2).

A throw-away script. It WRITES to the real Family Link account: it raises
and restores one app's daily limit, and grants and cancels one device's
bonus time. Every write is paired with a restore in the same run, and the
script prints exactly what it changed so it can be reverted by hand if
anything goes wrong.

Answers these ADR-0046 questions:
  1. Can we raise one app's daily limit and read back the original value?
  2. Is device bonus time device-wide or per-app?
(Question 3 — writes from a second, non-managing parent account — needs
that parent's own cookie file; question 4 — cookie longevity — is the
401/403 log this script appends to on every run.)

Setup
-----
Fill in these variables in the repo's .env (never hardcode real ids/names
in this file or any other committed file):

    FAMILYLINK_COOKIE_FILE         path to the cookie file (see
                                   scripts/familylink_list.py's docstring
                                   for how to get one)
    FAMILYLINK_TEST_CHILD_ID       the child's Family Link person id
                                   (from scripts/familylink_list.py's output)
    FAMILYLINK_TEST_APP_PACKAGE    package name of the app to test the
                                   limit-raise on (pick one that already
                                   has a limit, so there's something to
                                   restore)
    FAMILYLINK_TEST_DEVICE_ID      device id to test bonus time on
                                   (optional; only needed for --bonus)

Run
---
    python3 scripts/familylink_write_spike.py --app-limit
    python3 scripts/familylink_write_spike.py --bonus
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from familylink_list import BASE_URL, ORIGIN, USER_AGENT, auth_headers, load_cookies  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = Path(__import__("os").environ.get("KIDS_TADA_ENV_FILE") or REPO_ROOT / ".env")
LOG_FILE = Path(__file__).with_name("familylink_write_spike.log")


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip()
    return env


def require(env: dict[str, str], key: str) -> str:
    value = env.get(key) or __import__("os").environ.get(key)
    if not value:
        sys.exit(f"Missing {key} in .env. See this script's docstring for the required variables.")
    return value


def log_result(action: str, status: int, note: str = "") -> None:
    ts = datetime.now(timezone.utc).isoformat()
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"{ts}\t{action}\t{status}\t{note}\n")
    if status in (401, 403):
        print(f"!! {status} logged to {LOG_FILE} -- cookies may have expired (ADR-0046 Q4)")


def call(method: str, path: str, headers: dict[str, str], body: object = None,
         params: list[tuple[str, str]] | None = None,
         http_method_override: str | None = None) -> tuple[int, object]:
    url = f"{BASE_URL}/{path}"
    query = list(params or [])
    if http_method_override:
        query.append(("$httpMethod", http_method_override))
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    call_headers = dict(headers)
    if data is not None:
        # Writes are JSPB (positional-array JSON); plain application/json, which
        # reads are happy with, gets rejected with a confusing 400 on writes.
        call_headers["Content-Type"] = "application/json+protobuf"
    print(f"→ {method} {url}")
    request = urllib.request.Request(url, data=data, headers=call_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            print(f"  ← HTTP {response.status}")
            log_result(f"{method} {path}", response.status)
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body_text = err.read().decode("utf-8", errors="replace")[:500]
        print(f"  ← HTTP {err.code}: {body_text}")
        log_result(f"{method} {path}", err.code, body_text[:200])
        return err.code, None


# ─── Question 1: app daily limit, raise + read back + restore ────────────────

APPSANDUSAGE_PARAMS = [
    ("capabilities", "CAPABILITY_APP_USAGE_SESSION"),
    ("capabilities", "CAPABILITY_SUPERVISION_CAPABILITIES"),
]


def get_appsandusage(child_id: str, headers: dict[str, str]) -> dict | None:
    status, data = call(
        "GET", f"people/{child_id}/appsandusage", headers, params=APPSANDUSAGE_PARAMS,
    )
    return data if status == 200 else None


def get_app_usage_limit(child_id: str, package_name: str, headers: dict[str, str]) -> dict | None:
    data = get_appsandusage(child_id, headers)
    if not data:
        return None
    for app in data.get("apps", []):
        if app.get("packageName") == package_name:
            return (app.get("supervisionSetting") or {}).get("usageLimit")
    return None


def set_app_limit(child_id: str, package_name: str, minutes: int | None, headers: dict[str, str]) -> int:
    """minutes=None disables the limit (follows the device's own limit)."""
    if minutes is None:
        inner = [[package_name]]
    else:
        inner = [[package_name], None, [minutes, 1]]
    body = [child_id, [inner]]
    status, _ = call(
        "POST", f"people/{child_id}/apps:updateRestrictions", headers, body,
    )
    return status


def spike_app_limit(child_id: str, package_name: str, headers: dict[str, str]) -> None:
    print("\n=== Question 1: app daily limit ===")
    original = get_app_usage_limit(child_id, package_name, headers)
    print("Current limit:", original)
    original_minutes = (original or {}).get("dailyUsageLimitMins")

    test_minutes = (original_minutes or 0) + 5
    print(f"\nRaising limit to {test_minutes} minutes...")
    status = set_app_limit(child_id, package_name, test_minutes, headers)
    if status != 200:
        print("Write failed, nothing to restore.")
        return

    readback = get_app_usage_limit(child_id, package_name, headers)
    print("Read back after raise:", readback)

    print(f"\nRestoring original limit ({original_minutes} minutes)...")
    restore_status = set_app_limit(child_id, package_name, original_minutes, headers)
    final = get_app_usage_limit(child_id, package_name, headers)
    print("Read back after restore:", final)
    if final == original:
        print("\nRESULT: restore verified exact-match against the original value.")
    else:
        print(
            "\nRESULT: restore did NOT come back identical -- check by hand in the "
            "Family Link app. Original was:", original, " now:", final,
        )


# ─── Question 2: bonus time, device-wide or per-app? ─────────────────────────


def spike_bonus_time(child_id: str, device_id: str, headers: dict[str, str], bonus_minutes: int = 5) -> None:
    print("\n=== Question 2: bonus time scope ===")
    print("Apps/usage before bonus:")
    before = get_appsandusage(child_id, headers)
    if before:
        for app in before.get("apps", []):
            setting = (app.get("supervisionSetting") or {})
            if setting.get("hidden") or setting.get("usageLimit"):
                print("  -", app.get("title"), setting)

    bonus_seconds = bonus_minutes * 60
    body = [
        None, child_id,
        [[None, None, 10, device_id, None, None, None, None, None, None, None, None, None,
          [[bonus_seconds, 0]]]],
        [1],
    ]
    status, response = call("POST", f"people/{child_id}/timeLimitOverrides:batchCreate", headers, body)
    if status != 200:
        print("Bonus grant failed.")
        return
    print("Bonus grant response:", response)

    print("\nApps/usage after bonus (compare per-app blocks/limits above to see if they changed):")
    after = get_appsandusage(child_id, headers)
    if after:
        for app in after.get("apps", []):
            setting = (app.get("supervisionSetting") or {})
            if setting.get("hidden") or setting.get("usageLimit"):
                print("  -", app.get("title"), setting)

    # response shape: [[None, serverTimestamp], [[override_id, createdMs, 10, deviceId, ...], ...]]
    override_id = None
    try:
        override_id = response[1][0][0]
    except (IndexError, TypeError):
        pass
    if override_id:
        print(f"\nCancelling bonus override {override_id}...")
        call(
            "POST", f"people/{child_id}/timeLimitOverride/{override_id}", headers,
            http_method_override="DELETE",
        )
    else:
        print(
            "\nCould not find the override id to cancel automatically -- cancel the "
            "bonus by hand in the Family Link app."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--app-limit", action="store_true", help="run question 1 (app daily limit)")
    parser.add_argument("--bonus", action="store_true", help="run question 2 (bonus time scope)")
    parser.add_argument("--bonus-minutes", type=int, default=5)
    args = parser.parse_args()
    if not args.app_limit and not args.bonus:
        parser.error("pass --app-limit, --bonus, or both")

    env = load_env(ENV_FILE)
    cookie_file = Path(require(env, "FAMILYLINK_COOKIE_FILE"))
    child_id = require(env, "FAMILYLINK_TEST_CHILD_ID")
    headers = auth_headers(load_cookies(cookie_file))

    if args.app_limit:
        package_name = require(env, "FAMILYLINK_TEST_APP_PACKAGE")
        spike_app_limit(child_id, package_name, headers)

    if args.bonus:
        device_id = require(env, "FAMILYLINK_TEST_DEVICE_ID")
        spike_bonus_time(child_id, device_id, headers, args.bonus_minutes)

    print(f"\n401/403 log (ADR-0046 Q4): {LOG_FILE}")


if __name__ == "__main__":
    main()
