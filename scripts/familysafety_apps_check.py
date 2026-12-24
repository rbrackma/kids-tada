"""What Microsoft tells about a child's apps and their limits (ADR-0082, step 3). ONLY READS.

Run it ON THE NAS, in the deployment directory. It runs inside the module's container, with the
sign-in made in Admin, so nothing has to be rebuilt or typed:

    sudo docker exec -i kids-tada-familysafety python - < scripts/familysafety_apps_check.py

What it prints holds no name of a child or an app, no account id and no token: it can be sent on.
To compare with the Family Safety app, the same with the apps' names, for your eyes only:

    sudo docker exec -i kids-tada-familysafety python - --names < scripts/familysafety_apps_check.py

It can't change anything: every request that isn't a plain read of Family Safety is refused before it
leaves. The sign-in isn't renewed here either, as that would use up the module's own; the module is asked
to do it.
"""
import sys
import urllib.request
from collections import Counter
from datetime import UTC, datetime, timedelta

from app.api.deps import credentials_path
from app.services import familysafety_client as fs

MODULE = "http://localhost:8008/admin/status"
PLATFORMS = ("Windows", "Xbox", "Mobile")
RANGES = (1, 6)  # days; Microsoft refuses 7 and more


def only_reads(method, url, body, headers, send=fs._urllib_transport):
    if method != "GET" or body is not None or not url.startswith(f"{fs.API_BASE}/"):
        raise fs.FamilySafetyError("Stopped: this check only reads.")
    return send(method, url, body, headers)


def shape(value, key=""):
    """A value without what could name somebody: its kind, and numbers, switches and times as they are."""
    if isinstance(value, dict):
        return {k: shape(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [shape(v, key) for v in value[:2]] + ([f"... {len(value)} in all"] if len(value) > 2 else [])
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if key in ("start", "end", "allowance", "blockState", "appTimeEnforcementPolicy"):
        return value
    return "<text>"


def ask(client, path, platform, params=None):
    try:
        return client._request("GET", path, platform=platform, params=params), None
    except fs.FamilySafetyAuthError:
        raise
    except fs.FamilySafetyError as exc:
        return None, str(exc)


def kind(app_id):
    head, sep, _ = str(app_id).partition(":")
    return f"{head}:" if sep and len(head) <= 6 else "other"


def check_platform(client, member_id, platform, names):
    settings, problem = ask(client, f"/v2/AppLimits/settings/{member_id}", platform)
    print(f"\n  {platform}")
    print(f"    app limits switched on: {settings.get('enabled') if isinstance(settings, dict) else problem}")
    shown = {}
    for days in RANGES:
        end = datetime.now(UTC)
        stamps = {"beginTime": (end - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"), "endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ")}
        report, problem = ask(client, f"/v4/activityReport/appUsage/{member_id}", platform, stamps)
        if problem:
            print(f"    {days} day(s): {problem}")
            continue
        entries = report.get("appActivity") if isinstance(report, dict) else None
        if not isinstance(entries, list):
            print(f"    {days} day(s): no list of apps in the answer; it has {sorted(report) if isinstance(report, dict) else type(report).__name__}")
            continue
        apps = [a for a in entries if isinstance(a, dict)]
        shown[days] = apps
        print(f"    {days} day(s): {len(apps)} apps, {sum(bool(a.get('usage')) for a in apps)} used, "
              f"{sum(bool(a.get('policy')) for a in apps)} with a limit or rule, blocked: {dict(Counter(str(a.get('blockState')) for a in apps))}")
    if not shown:
        return
    apps = shown[max(shown)]
    print(f"    ids start with: {dict(Counter(kind(a.get('appId')) for a in apps))}")
    print(f"    an app has: {sorted({k for a in apps for k in a})}")
    if len(shown) == 2:
        ids = [{a.get("appId") for a in shown[d]} for d in RANGES]
        print(f"    in 6 days but not in 1: {len(ids[1] - ids[0])}, the other way: {len(ids[0] - ids[1])}")
    kinds = []
    for app in apps:
        rule = shape(app.get("policy"))
        if rule and rule not in kinds:
            kinds.append(rule)
    for rule in kinds[:3]:
        print(f"    a rule looks like: {rule}")
    if names:
        for app in sorted(apps, key=lambda a: str(a.get("displayName")).lower()):
            print(f"      {'limit/rule' if app.get('policy') else '          '}  {app.get('blockState')}  {app.get('displayName')}")


def main(names):
    try:
        urllib.request.urlopen(MODULE, timeout=60).read()  # the module renews its sign-in if needed
    except OSError as exc:
        print(f"(The module didn't answer its status: {type(exc).__name__}.)")
    creds = fs.Credentials.load(credentials_path())
    if not creds.usable(datetime.now(UTC)):
        sys.exit("The module's sign-in isn't valid now. Look at Admin -> Famille -> Écrans -> Family Safety, then try again.")
    client = fs.FamilySafetyClient(credentials=creds, transport=only_reads)
    children = [m for m in client.get_members() if m["supervised"]]
    print(f"{datetime.now():%Y-%m-%d %H:%M}  Family Safety apps check, read-only. Children: {len(children)}")
    for number, child in enumerate(children, 1):
        print(f"\nCHILD {number}{'  ' + child['first_name'] if names else ''}")
        for platform in PLATFORMS:
            check_platform(client, child["id"], platform, names)
    if names:
        print("\nThis output has names in it: compare it with the app, and send it to nobody.")


if __name__ == "__main__":
    try:
        main("--names" in sys.argv[1:])
    except fs.FamilySafetyError as exc:
        sys.exit(f"Stopped: {exc}")
