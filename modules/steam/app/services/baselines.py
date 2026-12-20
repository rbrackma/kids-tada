"""Minutes played per day, from Steam's running totals (ADR-0048; ADR-0064 step 1).

Steam has no "played today" figure, only a running total per child since each game was first
played. The module saves that total the first time it sees a day (`DailyBaseline`); the
minutes played on a day are the next day's total minus that day's. Until ADR-0064 the total
was only saved when someone opened Admin's Steam section, so most days had nothing: the
`record_baselines` job now saves it every few minutes, so each day's figure starts within
minutes of midnight.

An estimate, as before: Steam may report play with a delay, and a day the module was down
from midnight onwards starts late.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import DailyBaseline


def ensure_baseline(db: Session, child_id: str, day: str, total_seconds: int) -> DailyBaseline:
    """The day's baseline, saved now if this is the first time the day is seen."""
    baseline = db.get(DailyBaseline, (child_id, day))
    if baseline is None:
        baseline = DailyBaseline(child_id=child_id, day=day, total_seconds=total_seconds)
        db.add(baseline)
        db.commit()
    return baseline


def record_baselines(db: Session, totals: dict[str, int], day: str) -> int:
    """Saves today's baseline for every configured child Steam reported a total for. Returns
    how many were new."""
    new = 0
    for child in settings.children:
        total = totals.get(child.steamid)
        if total is None or db.get(DailyBaseline, (child.id, day)) is not None:
            continue
        ensure_baseline(db, child.id, day, total)
        new += 1
    return new


def played_days(db: Session, child_id: str, since: date) -> list[dict]:
    """Minutes played on each finished day from `since`: a day needs its own baseline and the
    next day's. A day with either missing is left out rather than guessed; today is left out
    too (GET /today has the live estimate)."""
    rows = (
        db.query(DailyBaseline)
        .filter(DailyBaseline.child_id == child_id, DailyBaseline.day >= since.isoformat())
        .order_by(DailyBaseline.day)
        .all()
    )
    by_day = {r.day: r.total_seconds for r in rows}
    out = []
    for day_text, total in by_day.items():
        next_day = (date.fromisoformat(day_text) + timedelta(days=1)).isoformat()
        if next_day in by_day:
            out.append({"day": day_text, "minutes": max(0, by_day[next_day] - total) // 60})
    return out
