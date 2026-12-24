#!/usr/bin/env python3
"""Family Link session lab: how long does a Google session live, per keep-alive strategy?

Runs one strategy against one Google session for as long as the session lives, and writes
every step to a JSON-lines log. Start one process per strategy, **each with its own
sign-in**: two copies of one session used from two places fork it, Google ends it, and the
comparison means nothing. That includes the NAS. Never give a lab the cookie the NAS uses.

Strategies:
  control   reads only: a validity check every --check minutes, never refreshes.
            How long Google keeps a session that nobody rotates.
  rotate    today's module (ADR-0052): RotateCookies every --rotate minutes with the
            cookies as one flat header, Chrome user agent, values written back by name.
  jar       like a browser's cookie store: cookies kept per domain and path (from a
            JSON export by scripts/familylink_lab_export.py, including accounts.google.com's __Host-
            cookies), RotateCookies sent the way accounts.google.com sends it, with the
            user agent of the browser the cookies came from.
  browse    jar + what an open Family Link tab does: also loads familylink.google.com
            and accounts.google.com/ListAccounts every --rotate minutes, keeping every
            Set-Cookie.

Only reads are sent to Family Link (families/mine/members). Nothing is ever granted or
changed. Cookie values are never logged or printed: only names, and whether they changed.

    python scripts/familylink_session_lab.py --strategy jar --cookies %USERPROFILE%/familylink-lab/b.json
    python scripts/familylink_session_lab.py --report %USERPROFILE%/familylink-lab
"""

from __future__ import annotations

import argparse
import hashlib
import http.cookiejar
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

API = "https://kidsmanagement-pa.clients6.google.com/kidsmanagement/v1/families/mine/members"
API_KEY = "AIzaSyAQb1gupaJhY3CXQy2xmTwJMcjmot3M2hw"  # the Family Link web app's public key
FL_ORIGIN = "https://familylink.google.com"
ROTATE_URL = "https://accounts.google.com/RotateCookies"
ROTATE_BODY = b'[000,"-0000000000000000000"]'
LIST_ACCOUNTS = "https://accounts.google.com/ListAccounts?gpsia=1&source=ogb&laf=b"
CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
FIREFOX_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:146.0) Gecko/20100101 Firefox/146.0"
WATCHED = ("__Secure-1PSIDTS", "__Secure-3PSIDTS", "__Secure-1PSIDRTS", "SIDCC", "__Host-1PLSID", "LSID")


# ─── Cookies ────────────────────────────────────────────────────────────────────

def load_jar(path: Path) -> http.cookiejar.CookieJar:
    """A Cookie-Editor JSON export keeps domain, path and host-only flags; a plain
    `name=value; …` header line doesn't, so its cookies are all put on .google.com."""
    text = path.read_text(encoding="utf-8").strip()
    jar = http.cookiejar.CookieJar()
    if text.startswith("["):
        for c in json.loads(text):
            domain = c["domain"]
            host_only = c.get("hostOnly", not domain.startswith("."))
            jar.set_cookie(_cookie(c["name"], c["value"], domain.lstrip(".") if host_only else
                                   ("." + domain.lstrip(".")), c.get("path", "/"),
                                   bool(c.get("secure", True)), c.get("expirationDate"), host_only))
    else:
        for part in text.split(";"):
            if "=" in part:
                name, value = part.strip().split("=", 1)
                jar.set_cookie(_cookie(name, value, ".google.com", "/", True, None, False))
    return jar


def _cookie(name, value, domain, path, secure, expires, host_only) -> http.cookiejar.Cookie:
    return http.cookiejar.Cookie(
        0, name, value, None, False, domain, not host_only, domain.startswith("."), path, True,
        secure, int(expires) if expires else None, expires is None, None, None, {})


def save_jar(jar: http.cookiejar.CookieJar, path: Path) -> None:
    rows = [{"name": c.name, "value": c.value, "domain": c.domain, "path": c.path, "secure": c.secure,
             "hostOnly": not c.domain_specified, "expirationDate": c.expires} for c in jar]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows), encoding="utf-8")
    os.replace(tmp, path)


def snapshot(jar) -> dict[str, str]:
    """name@domain -> a short fingerprint of the value (never the value itself)."""
    return {f"{c.name}@{c.domain}": hashlib.sha1(c.value.encode()).hexdigest()[:8] for c in jar}


def flat_header(jar, domain_suffix=".google.com") -> str:
    return "; ".join(f"{c.name}={c.value}" for c in jar if c.domain.endswith(domain_suffix.lstrip(".")))


# ─── Calls ──────────────────────────────────────────────────────────────────────

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # see the redirect, don't follow it
        return None


def opener(jar, follow=True):
    handlers = [urllib.request.HTTPCookieProcessor(jar)]
    if not follow:
        handlers.append(NoRedirect())
    return urllib.request.build_opener(*handlers)


def call(op, request) -> tuple[int, list[str]]:
    try:
        with op.open(request, timeout=30) as r:
            return r.status, [h.split("=", 1)[0] for h in (r.headers.get_all("Set-Cookie") or [])]
    except urllib.error.HTTPError as e:
        return e.code, [h.split("=", 1)[0] for h in (e.headers.get_all("Set-Cookie") or [])]
    except OSError as e:
        return -1, [type(e).__name__]


def sapisid(jar) -> str | None:
    by_name = {c.name: c.value for c in jar if c.domain.endswith("google.com")}
    return by_name.get("SAPISID") or by_name.get("__Secure-3PAPISID")


def check(jar, ua) -> int:
    sid = sapisid(jar)
    if not sid:
        return 0
    ts = int(time.time())
    digest = hashlib.sha1(f"{ts} {sid} {FL_ORIGIN}".encode()).hexdigest()
    req = urllib.request.Request(API, headers={
        "Authorization": f"SAPISIDHASH {ts}_{digest}", "X-Goog-Api-Key": API_KEY, "Origin": FL_ORIGIN,
        "Referer": FL_ORIGIN + "/", "User-Agent": ua, "Content-Type": "application/json"})
    return call(opener(jar), req)[0]


def rotate_jar(jar, ua) -> tuple[int, list[str]]:
    req = urllib.request.Request(ROTATE_URL, data=ROTATE_BODY, method="POST", headers={
        "Content-Type": "application/json", "Origin": "https://accounts.google.com",
        "Referer": "https://accounts.google.com/RotateCookiesPage", "User-Agent": ua})
    return call(opener(jar), req)


def browse(jar, ua) -> list[tuple[str, int, list[str]]]:
    out = []
    for url in (FL_ORIGIN + "/", LIST_ACCOUNTS):
        req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "text/html,*/*"})
        status, names = call(opener(jar), req)
        out.append((url.split("?")[0], status, names))
    return out


# ─── The run ────────────────────────────────────────────────────────────────────

def run(args) -> None:
    cookie_file = Path(args.cookies)
    state = cookie_file.with_name(cookie_file.stem + f".{args.strategy}.state.json")
    log_path = cookie_file.with_name(cookie_file.stem + f".{args.strategy}.log.jsonl")
    jar = load_jar(state if state.exists() else cookie_file)
    ua = args.user_agent or (CHROME_UA if args.strategy == "rotate" else FIREFOX_UA)
    started = time.time()
    if log_path.exists():
        first = json.loads(log_path.read_text(encoding="utf-8").splitlines()[0])
        started = first.get("t0", started)

    def log(event: str, **fields) -> None:
        age = int((time.time() - started) / 60)
        row = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "t0": started, "age_min": age,
               "strategy": args.strategy, "event": event, **fields}
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(f"[{row['at']}] {args.strategy:7} {age:4} min  {event} {fields if fields else ''}", flush=True)

    names = sorted({c.name for c in jar})
    log("start", cookies=names, has_host_plsid=any(n.endswith("PLSID") for n in names),
        has_rts=any(n.endswith("PSIDRTS") for n in names), ua="firefox" if "Firefox" in ua else "chrome")
    next_check = next_rotate = time.time()
    dead_checks = 0
    while True:
        now = time.time()
        if args.strategy != "control" and now >= next_rotate:
            before = snapshot(jar)
            if args.strategy == "rotate":
                status, set_names = rotate_flat_merge(jar, ua)
            else:
                status, set_names = rotate_jar(jar, ua)
            extra = browse(jar, ua) if args.strategy == "browse" else []
            after = snapshot(jar)
            changed = sorted(k for k in after if before.get(k) != after[k])
            log("refresh", status=status, set_cookie=set_names, changed=changed,
                psidts_renewed=any(k.startswith("__Secure-1PSIDTS@") for k in changed),
                browse=[(u, s) for u, s, _ in extra])
            save_jar(jar, state)
            next_rotate = now + args.rotate * 60 * random.uniform(0.9, 1.1)
        if now >= next_check:
            status = check(jar, ua)
            log("check", status=status, valid=status == 200)
            save_jar(jar, state)
            dead_checks = dead_checks + 1 if status in (401, 403) else 0
            if dead_checks >= 3:
                log("dead", lived_min=int((now - started) / 60))
                return
            next_check = now + args.check * 60
        time.sleep(15)


def rotate_flat_merge(jar, ua) -> tuple[int, list[str]]:
    """Today's module: flat header out, Set-Cookie values merged back by name only."""
    from http.cookies import SimpleCookie
    req = urllib.request.Request(ROTATE_URL, data=ROTATE_BODY, method="POST", headers={
        "Cookie": flat_header(jar), "Content-Type": "application/json",
        "Origin": "https://accounts.google.com", "User-Agent": ua})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            status, headers = r.status, r.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as e:
        return e.code, []
    except OSError as e:
        return -1, [type(e).__name__]
    fresh = {}
    for line in headers:
        sc = SimpleCookie()
        try:
            sc.load(line)
        except Exception:  # noqa: BLE001, S112 - one odd header must not lose the others
            continue
        for name, m in sc.items():
            if m.value and m["max-age"] != "0" and "1970" not in m["expires"]:
                fresh[name] = m.value
    for c in jar:
        if c.name in fresh and c.domain.endswith("google.com"):
            c.value = fresh[c.name]
    return status, sorted(fresh)


# ─── Report ─────────────────────────────────────────────────────────────────────

def report(folder: Path) -> None:
    for log_path in sorted(folder.glob("*.log.jsonl")):
        rows = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line]
        if not rows:
            continue
        checks = [r for r in rows if r["event"] == "check"]
        valid = [r for r in checks if r.get("valid")]
        refreshes = [r for r in rows if r["event"] == "refresh"]
        renewed = [r for r in refreshes if r.get("psidts_renewed")]
        dead = next((r for r in rows if r["event"] == "dead"), None)
        start = rows[0]
        print(f"{log_path.name}")
        print(f"  started {start['at']}  host PLSID: {start.get('has_host_plsid')}  RTS: {start.get('has_rts')}  ua: {start.get('ua')}")
        print(f"  {'DEAD after ' + str(dead['lived_min']) + ' min' if dead else 'alive'}; last valid check at "
              f"{valid[-1]['age_min'] if valid else '-'} min; {len(refreshes)} refreshes, "
              f"{len(renewed)} renewed __Secure-1PSIDTS"
              + (f" (last at {renewed[-1]['age_min']} min)" if renewed else ""))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--strategy", choices=["control", "rotate", "jar", "browse"])
    p.add_argument("--cookies", help="Cookie-Editor JSON export (preferred) or a name=value; … line")
    p.add_argument("--check", type=float, default=5, help="minutes between validity checks (5)")
    p.add_argument("--rotate", type=float, default=10, help="minutes between refreshes (10)")
    p.add_argument("--user-agent", help="override; default Firefox, Chrome for 'rotate'")
    p.add_argument("--report", metavar="FOLDER", help="summarise every lab log in FOLDER and exit")
    args = p.parse_args()
    if args.report:
        report(Path(args.report))
        return
    if not (args.strategy and args.cookies):
        p.error("--strategy and --cookies are required (or --report)")
    try:
        run(args)
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
