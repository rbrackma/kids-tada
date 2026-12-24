"""What the screens were used for, and when (ADR-0088): Admin → Écrans → Écran stats.

Every 15 minutes each screen-time module is asked for a child's use per app and day. The days are kept as
the services give them. The time of day is worked out here, from what was added since the reading before.
"""
from __future__ import annotations

import logging
import unicodedata
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import UsageApp, UsageCheck, UsageDay, UsageHour

logger = logging.getLogger("uvicorn.error")

READ_EVERY_MINUTES = 15
# Longer between two readings, and nobody knows when in between the time was used.
PLACED_WITHIN = timedelta(minutes=35)
FIRST_LOOK_BACK_DAYS = 6
KEEP_DAYS, KEEP_HOURS_DAYS = 400, 90
TIMEOUT_SECONDS = 90.0  # Microsoft: two calls per day looked at, seven days the first time

PROVIDERS = {"family_link": "familylink_provider_url", "family_safety": "familysafety_provider_url", "steam": "steam_provider_url"}
TOTAL = ""  # the app id of a service's own total for the day
PERIODS = ("day", "week", "month")


def _zone() -> ZoneInfo:
    return ZoneInfo(settings.timezone)


def _utc(moment: datetime) -> datetime:
    """As the database keeps it: UTC, without a time zone."""
    return moment.astimezone(UTC).replace(tzinfo=None)


def _local(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC).astimezone(_zone())


# ─── Reading ─────────────────────────────────────────────────────────────────


def read_all(db: Session, now: datetime | None = None) -> None:
    now = now or datetime.now(_zone())
    for child in settings.children:
        for provider, url_setting in PROVIDERS.items():
            url = getattr(settings, url_setting)
            if not url:
                continue
            try:
                read_one(db, child.id, provider, url, now)
            except Exception:
                db.rollback()
                logger.exception("Reading %s's use from %s failed (ADR-0088)", child.id, provider)
    forget_the_old(db, now.date())


def _since(check: UsageCheck, today: date, now: datetime) -> date:
    """Today; yesterday too at the first reading after midnight and after noon, as late figures still come in."""
    if check.read_at is None:
        since = today - timedelta(days=FIRST_LOOK_BACK_DAYS)
    else:
        last = _local(check.read_at)
        since = today
        if last.date() < today:
            since = max(last.date(), today - timedelta(days=FIRST_LOOK_BACK_DAYS))
        elif last.hour < 12 <= now.hour:
            since = today - timedelta(days=1)
    return max(since, check.not_before) if check.not_before else since


def read_one(db: Session, child_id: str, provider: str, url: str, now: datetime) -> None:
    check = db.get(UsageCheck, (child_id, provider))
    if check is None:
        check = UsageCheck(child_id=child_id, provider=provider, state="waiting")
        db.add(check)
    today = now.date()
    if check.not_before and check.not_before > today:  # emptied today: it starts again tomorrow
        return
    since = _since(check, today, now)
    try:
        response = httpx.get(f"{url.rstrip('/')}/people/{child_id}/usage", params={"since": since.isoformat()}, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError:
        response = None
    if response is None or response.is_error:
        # 422: this child has no account there. 404: a module from before this page.
        check.state = "not_linked" if response is not None and response.status_code == 422 else "failed"
        db.commit()
        return
    before = _local(check.read_at) if check.read_at else None
    for entry in response.json()["days"]:
        day = date.fromisoformat(entry["day"])
        if since <= day <= today:
            _write_day(db, child_id, provider, day, entry, now, before)
    check.state, check.read_at = "ok", _utc(now)
    db.commit()


def _write_day(db: Session, child_id: str, provider: str, day: date, entry: dict, now: datetime, before: datetime | None) -> None:
    known = {r.app_id: r for r in db.query(UsageDay).filter_by(child_id=child_id, provider=provider, day=day)}
    # Placed in an hour only if the reading before is recent: up to now, or up to midnight for yesterday's last minutes.
    until = now if day == now.date() else datetime.combine(day + timedelta(days=1), time(), now.tzinfo)
    place = before is not None and now - before <= PLACED_WITHIN and before < until
    figures = {TOTAL: int(entry["total_seconds"])}
    for app in entry["apps"]:
        figures[str(app["id"])] = int(app["seconds"])
        _name(db, provider, str(app["id"]), app.get("label"), app.get("icon"))
    for app_id, seconds in figures.items():
        row = known.get(app_id)
        added = seconds - (row.seconds if row else 0)
        if row is None:
            db.add(UsageDay(child_id=child_id, provider=provider, day=day, app_id=app_id, seconds=seconds))
        else:
            row.seconds = seconds
        if place and added > 0:
            _place(db, child_id, provider, app_id, added, day, until)


def _name(db: Session, provider: str, app_id: str, label: str | None, icon: str | None) -> None:
    row = db.get(UsageApp, (provider, app_id))
    if row is None:
        db.add(UsageApp(provider=provider, app_id=app_id, label=label, icon=icon))
        db.flush()
    elif label and (row.label, row.icon) != (label, icon):
        row.label, row.icon = label, icon


def _place(db: Session, child_id: str, provider: str, app_id: str, seconds: int, day: date, until: datetime) -> None:
    """These seconds were used just before `until`, as far as anyone can tell; never on another day."""
    end = _utc(until)
    start = max(end - timedelta(seconds=seconds), _utc(datetime.combine(day, time(), until.tzinfo)))
    hour = start.replace(minute=0, second=0, microsecond=0)
    while hour < end:
        part = int((min(end, hour + timedelta(hours=1)) - max(start, hour)).total_seconds())
        if part > 0:
            row = db.get(UsageHour, (child_id, hour, provider, app_id))
            if row is None:
                db.add(UsageHour(child_id=child_id, provider=provider, hour=hour, app_id=app_id, seconds=min(part, 3600)))
                db.flush()
            else:
                row.seconds = min(row.seconds + part, 3600)
        hour += timedelta(hours=1)


def forget_the_old(db: Session, today: date) -> None:
    db.query(UsageDay).filter(UsageDay.day < today - timedelta(days=KEEP_DAYS)).delete()
    oldest = datetime.combine(today - timedelta(days=KEEP_HOURS_DAYS), time())
    db.query(UsageHour).filter(UsageHour.hour < oldest).delete()
    db.commit()


def empty(db: Session, child_id: str, today: date | None = None) -> int:
    """Everything kept about this child's use. Starts again tomorrow: today's and the last days' figures
    would otherwise come straight back from the services."""
    today = today or datetime.now(_zone()).date()
    deleted = db.query(UsageDay).filter_by(child_id=child_id).delete()
    db.query(UsageHour).filter_by(child_id=child_id).delete()
    for provider in PROVIDERS:
        db.merge(UsageCheck(child_id=child_id, provider=provider, state="waiting", read_at=None, not_before=today + timedelta(days=1)))
    db.commit()
    return deleted


# ─── Adding up ───────────────────────────────────────────────────────────────


def bounds(period: str, day: date) -> tuple[date, date]:
    if period == "day":
        return day, day
    if period == "week":
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=6)
    if period == "month":
        start = day.replace(day=1)
        return start, (start + timedelta(days=31)).replace(day=1) - timedelta(days=1)
    raise ValueError(period)


def _same_name(label: str) -> str:
    plain = unicodedata.normalize("NFKD", label).casefold()
    return "".join(c for c in plain if c.isalnum())


def _computer(steam: int, family_safety: int) -> int:
    """Both see the same game on the same PC: the higher one, never the sum."""
    return max(steam, family_safety)


def _days(db: Session, child_id: str, start: date, end: date) -> dict[date, dict[str, dict[str, int]]]:
    """{day: {provider: {app id: seconds}}}, for the days that were read."""
    out: dict = defaultdict(lambda: defaultdict(dict))
    for row in db.query(UsageDay).filter(UsageDay.child_id == child_id, UsageDay.day >= start, UsageDay.day <= end):
        out[row.day][row.provider][row.app_id] = row.seconds
    return out


def _day_figures(of_day: dict[str, dict[str, int]]) -> dict[str, int]:
    phone, steam, safety = (of_day.get(p, {}).get(TOTAL, 0) for p in ("family_link", "steam", "family_safety"))
    return {"phone": phone, "computer": _computer(steam, safety)}


def _average(days: dict[date, dict], today: date) -> int | None:
    """Per day read. Today isn't over, so it only counts when there is nothing else."""
    totals = {d: sum(_day_figures(v).values()) for d, v in days.items()}
    finished = [s for d, s in totals.items() if d < today] or list(totals.values())
    return round(sum(finished) / len(finished)) if finished else None


def _apps(days: dict[date, dict], names: dict[tuple[str, str], UsageApp]) -> list[dict]:
    seconds: dict = defaultdict(lambda: defaultdict(dict))  # key -> day -> provider -> seconds
    shown: dict = {}
    for day, providers in days.items():
        for provider, apps in providers.items():
            for app_id, used in apps.items():
                if app_id == TOTAL or used <= 0:
                    continue
                app = names.get((provider, app_id))
                label = app.label if app else None
                # One line for a game that Steam and Family Safety name alike.
                key = ("computer", _same_name(label)) if provider != "family_link" and label and _same_name(label) else (provider, app_id)
                seconds[key][day][provider] = seconds[key][day].get(provider, 0) + used
                entry = shown.setdefault(key, {"id": app_id, "label": label, "icon": app.icon if app else None, "providers": set()})
                entry["providers"].add(provider)
                entry["icon"] = entry["icon"] or (app.icon if app else None)
    out = [
        {**shown[key], "providers": sorted(shown[key]["providers"]), "days": len(per_day),
         "seconds": sum(max(by.values()) for by in per_day.values())}
        for key, per_day in seconds.items()
    ]
    return sorted(out, key=lambda a: (-a["seconds"], a["label"] or ""))


def _hours(db: Session, child_id: str, start: date, end: date, names: dict[tuple[str, str], UsageApp]) -> list[dict]:
    """24 lines, by the family's own clock: seconds over the whole period, and that hour's first apps."""
    zone = _zone()
    first, last = (_utc(datetime.combine(d, time(), zone)) for d in (start, end + timedelta(days=1)))
    rows = db.query(UsageHour).filter(UsageHour.child_id == child_id, UsageHour.hour >= first, UsageHour.hour < last)
    totals: dict = defaultdict(dict)  # moment -> provider -> seconds
    apps: dict = defaultdict(lambda: defaultdict(dict))  # hour -> name -> provider -> seconds
    for row in rows:
        if row.app_id == TOTAL:
            totals[row.hour][row.provider] = row.seconds
        else:
            app = names.get((row.provider, row.app_id))
            by = apps[_local(row.hour).hour][app.label if app and app.label else row.app_id]
            by[row.provider] = by.get(row.provider, 0) + row.seconds
    out = [{"hour": h, "phone": 0, "computer": 0, "apps": []} for h in range(24)]
    for moment, by in totals.items():
        line = out[_local(moment).hour]
        line["phone"] += by.get("family_link", 0)
        line["computer"] += _computer(by.get("steam", 0), by.get("family_safety", 0))
    for hour, found in apps.items():
        most = sorted(((max(by.values()), label) for label, by in found.items()), reverse=True)[:3]
        out[hour]["apps"] = [{"label": label, "seconds": s} for s, label in most]
    return out


def summary(db: Session, child_id: str, period: str, day: date | None = None, today: date | None = None) -> dict:
    today = today or datetime.now(_zone()).date()
    start, end = bounds(period, day or today)
    if child_id not in {c.id for c in settings.children}:
        raise LookupError(child_id)
    days = _days(db, child_id, start, end)
    before = bounds(period, start - timedelta(days=1))
    names = {(a.provider, a.app_id): a for a in db.query(UsageApp)}
    figures = {d: _day_figures(v) for d, v in days.items()}
    first_hour = db.query(func.min(UsageHour.hour)).filter(UsageHour.child_id == child_id).scalar()
    hours_since = _local(first_hour).date() if first_hour else None
    checks = {c.provider: c for c in db.query(UsageCheck).filter_by(child_id=child_id)}
    return {
        "child": child_id,
        "period": {"kind": period, "start": start, "end": end},
        "total_seconds": sum(sum(f.values()) for f in figures.values()),
        "phone_seconds": sum(f["phone"] for f in figures.values()),
        "computer_seconds": sum(f["computer"] for f in figures.values()),
        "average_seconds": _average(days, today),
        "previous_average_seconds": _average(_days(db, child_id, *before), today),
        # A day nobody read has null, which isn't the same as a day without a screen.
        "days": [
            {"day": d, "phone": figures[d]["phone"] if d in figures else None, "computer": figures[d]["computer"] if d in figures else None}
            for d in (start + timedelta(days=i) for i in range((end - start).days + 1))
        ],
        "apps": _apps(days, names),
        "hours": _hours(db, child_id, start, end, names),
        # How many days the hours cover, for their average.
        "hour_days": max(0, (min(end, today) - max(start, hours_since)).days + 1) if hours_since else 0,
        # The same time seen by both: the page then says that it counts it once.
        "counted_once": any(v.get("steam", {}).get(TOTAL) and v.get("family_safety", {}).get(TOTAL) for v in days.values()),
        "first_day": db.query(func.min(UsageDay.day)).filter(UsageDay.child_id == child_id).scalar(),
        "hours_since": hours_since,
        "starts_again": max((c.not_before for c in checks.values() if c.not_before and c.not_before > today), default=None),
        "services": [
            {"id": p, "state": checks[p].state if p in checks else "waiting",
             "read_at": checks[p].read_at.replace(tzinfo=UTC) if p in checks and checks[p].read_at else None}
            for p, url_setting in PROVIDERS.items() if getattr(settings, url_setting)
        ],
    }
