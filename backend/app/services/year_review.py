"""The year in review (ADR-0064, step 5): one child's year, told as a story in Admin.

The same figures as 📊 Stats, from the same functions, so the two never disagree. Only what is good
to look back on together: coins lost, penalties and half-done lists stay in Stats.

The kiosk's card is a shorter version of it, off until a parent switches it on in Admin, and only
there from Christmas to early January.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.models import RewardPurchase, TaskDayCount, YearReviewCardSettings
from app.services import stats
from app.services.coins import pooled_child_ids

KINDS = ("year", "school_year")
POT = "common"

_SETTINGS_ID = "global"
CARD_FROM = (12, 25)  # month, day: both included, over New Year
CARD_UNTIL = (1, 6)


def default_day(kind: str, today: date) -> date:
    """In January, the calendar year to look back on is the one that has just ended."""
    if kind == "year" and today.month == 1:
        return date(today.year - 1, 12, 31)
    return today


def _best_month(coins: dict) -> dict | None:
    """The month with the most coins earned, the first one if several have as many."""
    best = max(coins["rate"], key=lambda month: month["earned"])
    return {"start": best["start"], "earned": best["earned"]} if best["earned"] else None


def _longest_run(db: Session, child_id: str, period: stats.Period) -> dict | None:
    """The longest run of days with every task done, all lists together.

    A day without a row had no task to do (or the NAS was off): it neither counts nor breaks the
    run, so a list for weekdays only can still run over a weekend.
    """
    rows = (
        db.query(TaskDayCount)
        .filter(TaskDayCount.child_id == child_id, TaskDayCount.day >= period.start, TaskDayCount.day <= period.end)
        .all()
    )
    days: dict[date, list[int]] = defaultdict(lambda: [0, 0])
    for row in rows:
        days[row.day][0] += row.tasks_total
        days[row.day][1] += row.tasks_done
    best: list[date] = []
    run: list[date] = []
    for day in sorted(days):
        total, done = days[day]
        if not total:
            continue
        run = [*run, day] if done >= total else []
        if len(run) > len(best):
            best = run
    return {"days": len(best), "start": best[0].isoformat(), "end": best[-1].isoformat()} if best else None


def _rewards(db: Session, child_id: str, period: stats.Period) -> list[dict]:
    """The rewards bought, in order: the child's own, and the family pot's if they share it."""
    lo, hi = stats._bounds(period)
    owners = [child_id, POT] if child_id in pooled_child_ids() else [child_id]
    rows = (
        db.query(RewardPurchase)
        .filter(RewardPurchase.owner_id.in_(owners), RewardPurchase.purchased_at >= lo,
                RewardPurchase.purchased_at < hi, RewardPurchase.undone_at.is_(None))
        .order_by(RewardPurchase.purchased_at)
        .all()
    )
    return [{"date": stats._local_day(p.purchased_at).isoformat(), "title": p.title, "coins": p.coin_cost,
             "shared": p.owner_id == POT} for p in rows]


def year_review(db: Session, child_id: str, kind: str = "year", day: date | None = None) -> dict:
    if kind not in KINDS:
        raise ValueError(kind)
    if child_id == stats.FAMILY:  # a story is one child's; siblings are never put side by side
        raise LookupError(child_id)
    ids = stats._child_ids(child_id)
    today = stats.today_local()
    period = stats.period_containing(kind, day or default_day(kind, today))
    coins = stats._coins(db, ids, period)
    screen_time = stats._screen_time(db, ids, period)
    bonuses = stats._bonuses(db, ids, period)
    return {
        "child": child_id,
        "period": {"kind": kind, "start": period.start.isoformat(), "end": period.end.isoformat()},
        "running": period.start <= today <= period.end,
        "coins": {"earned": coins["earned"], "best_month": _best_month(coins)},
        "tasks": {"done": stats._tasks(db, ids, period)["done"], "longest_run": _longest_run(db, child_id, period)},
        "rewards": _rewards(db, child_id, period),
        "screen_time": {"earned": screen_time["earned"], "steam_played": screen_time["played"].get("steam", 0)},
        "bonuses": {"count": bonuses["count"], "coins": bonuses["coins"],
                    "messages": [{k: m[k] for k in ("date", "coins", "message")} for m in bonuses["messages"]]},
        "countdowns_in_time": stats._countdowns(db, ids, period)["in_time"],
        "recorded_since": stats.recorded_since(db),
    }


def card_enabled(db: Session) -> bool:
    row = db.get(YearReviewCardSettings, _SETTINGS_ID)
    return row is not None and row.enabled


def set_card_enabled(db: Session, enabled: bool) -> None:
    row = db.get(YearReviewCardSettings, _SETTINGS_ID)
    if row is None:
        row = YearReviewCardSettings(id=_SETTINGS_ID)
        db.add(row)
    row.enabled = enabled
    db.commit()


def card_season(day: date) -> bool:
    return (day.month, day.day) >= CARD_FROM or (day.month, day.day) <= CARD_UNTIL


def kiosk_card(db: Session, child_id: str) -> dict | None:
    """What the child's own column shows, or None when there is nothing to show today."""
    if not card_enabled(db) or not card_season(stats.today_local()):
        return None
    review = year_review(db, child_id)
    if not (review["coins"]["earned"] or review["rewards"] or review["bonuses"]["count"]):
        return None
    return {"year": int(review["period"]["start"][:4]), **{k: review[k] for k in ("coins", "rewards", "bonuses")}}
