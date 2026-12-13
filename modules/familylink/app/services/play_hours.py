"""When a child can use the device today: the hours *outside* bedtime and school time.

Family Link stores the opposite of what a child (or a parent) wants to read: when the
device is locked. The kiosk's 🎮 card and Admin show "play from 06:30 to 21:40", like
Steam's playtime hours; this turns the weekly schedule into that.

Today's morning is the end of *yesterday's* bedtime when it crosses midnight (21:40 → 06:30
locks until 06:30 today); today's evening is today's own bedtime. The answer has the shape
the Steam module uses: {"mode": "all"} / {"mode": "none"} / {"mode": "range", "from", "to"}
/ {"mode": "custom", "ranges": [[from, to], ...]}, so the kiosk shows both the same way.
"""

from app.services.familylink_client import WEEKDAYS

DAY = 24 * 60


def _minutes(hm: str) -> int:
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def _text(minutes: int) -> str:
    return "24:00" if minutes >= DAY else f"{minutes // 60:02d}:{minutes % 60:02d}"


def _window(day: dict, kind: str) -> tuple[int, int] | None:
    w = day.get(kind)
    if not w or not w.get("on") or not w.get("from") or not w.get("to"):
        return None
    return _minutes(w["from"]), _minutes(w["to"])


def locked_today(schedule: dict, weekday: int) -> list[tuple[int, int]]:
    """Today's locked stretches, as minutes since midnight. `weekday`: 0 = Monday."""
    if not schedule.get("days"):
        return []
    days = {d["day"]: d for d in schedule["days"]}
    today = days.get(WEEKDAYS[weekday], {})
    yesterday = days.get(WEEKDAYS[(weekday - 1) % 7], {})
    bedtime_on = schedule.get("bedtime_on") is not False
    locked = []
    if bedtime_on:
        night = _window(yesterday, "bedtime")
        if night and night[0] > night[1]:  # crossed midnight: locked until its end this morning
            locked.append((0, night[1]))
        evening = _window(today, "bedtime")
        if evening:
            start, end = evening
            locked.append((start, end) if start < end else (start, DAY))
    school = _window(today, "school")
    if school:
        start, end = school
        locked.append((start, end) if start < end else (start, DAY))
    return locked


def play_hours(schedule: dict, weekday: int) -> dict:
    """The complement of today's locked stretches, in the Steam module's shape."""
    free, cursor = [], 0
    for start, end in sorted(locked_today(schedule, weekday)):
        if start > cursor:
            free.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < DAY:
        free.append((cursor, DAY))
    if not free:
        return {"mode": "none"}
    if free == [(0, DAY)]:
        return {"mode": "all"}
    if len(free) == 1:
        return {"mode": "range", "from": _text(free[0][0]), "to": _text(free[0][1])}
    return {"mode": "custom", "ranges": [[_text(a), _text(b)] for a, b in free]}
