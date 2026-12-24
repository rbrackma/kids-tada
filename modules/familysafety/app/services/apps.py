"""What Microsoft's activity report says about a child's Windows apps, made simple (ADR-0082).

Read on a real family with scripts/familysafety_apps_check.py: the report lists every app, used or
not, each with its rule. A limit is one allowance per weekday, in milliseconds.
"""

from __future__ import annotations

from app.services.familysafety_client import DAY_MINUTES, DAYS, FamilySafetyError, parse_time


def parse_apps(report: object) -> list[dict]:
    """[{id, label, icon, state, days, hours}], by name. `state`: limited, blocked or free.
    `days`: minutes per weekday, Sunday first, None = no limit that day; None altogether when
    there is a limit that can't be read, which must not pass for « no limit »."""
    entries = report.get("appActivity") if isinstance(report, dict) else None
    if not isinstance(entries, list):
        raise FamilySafetyError("Microsoft didn't list the apps.")
    apps = [_app(e) for e in entries if isinstance(e, dict) and e.get("appId")]
    return sorted(apps, key=lambda a: a["label"].casefold())


def parse_usage(report: object) -> list[dict]:
    """[{id, label, icon, seconds}] of the apps used in the report's time (ADR-0088)."""
    used = {
        str(e["appId"]): e["usage"] // 1000
        for e in (report.get("appActivity") or [] if isinstance(report, dict) else [])
        if isinstance(e, dict) and e.get("appId") and isinstance(e.get("usage"), int) and e["usage"] >= 1000
    }
    return [{"id": a["id"], "label": a["label"], "icon": a["icon"], "seconds": used[a["id"]]}
            for a in parse_apps(report) if a["id"] in used]


def _app(entry: dict) -> dict:
    policy = entry.get("policy") if isinstance(entry.get("policy"), dict) else {}
    icon = entry.get("iconUrl")
    limits = [policy.get(day) for day in DAYS] if policy.get("enabled", True) else []
    limited = any(limits)
    days = None
    if limited:
        try:
            days = [_minutes(day) for day in limits]
            limited = any(m is not None for m in days) or any(_has_hours(day) for day in limits)
        except (TypeError, ValueError, KeyError, AttributeError):
            pass
    # « BlockedAlways » is a parent's choice. Another « Blocked… » on an app with a limit can be today's
    # time running out: it stays among the limits.
    block = str(entry.get("blockState") or "").lower()
    blocked = block == "blockedalways" or policy.get("blocked") is True or (block.startswith("blocked") and not limited)
    return {
        "id": str(entry["appId"]),
        "label": str(entry.get("displayName") or policy.get("displayName") or str(entry["appId"]).partition(":")[2] or entry["appId"]),
        "icon": icon if isinstance(icon, str) and icon.startswith("https://") else None,
        "state": "blocked" if blocked else "limited" if limited else "free",
        "days": days if limited and not blocked else None,
        "hours": limited and not blocked and any(_has_hours(day) for day in limits),
    }


def _minutes(day: dict | None) -> int | None:
    if day is None:
        return None
    minutes = int(day["allowance"]) // 60_000
    return None if minutes >= DAY_MINUTES else minutes


def _has_hours(day: object) -> bool:
    """Allowed only at certain hours that day. An empty list is how Microsoft writes none."""
    if not isinstance(day, dict) or not day.get("intervalsEnabled") or not day.get("intervals"):
        return False
    try:
        return [(parse_time(i["start"]), parse_time(i["end"])) for i in day["intervals"]] != [(0, DAY_MINUTES)]
    except (TypeError, ValueError, KeyError):
        return True
