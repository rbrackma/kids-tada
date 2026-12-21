"""What is feasible: how long each reward takes at a child's recent pace (ADR-0064, step 4).

The pace is the coins a child kept per day over the last 8 weeks: earned minus lost (penalties,
removals), purchases left aside. School holidays are left out (ADR-0064, open question 3),
worked out the way the kiosk does (ADR-0061): from the timetable, a run of more than 3 days
in a row without a lesson held is holidays. A weekend or one day off stays normal. A child
with no timetable keeps every day, as on the kiosk: when we can't tell, nothing changes.

It is an estimate, and Admin says so. A figure for pricing a reward, not a promise.
"""
from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from itertools import pairwise

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinTransaction, Reward
from app.services import timetable
from app.services.coins import get_balance, get_common_balance, pooled_child_ids
from app.services.rewards import COMMON_BUCKET_ID
from app.services.stats import FAMILY, SPENT_REASONS, _local_day, _utc_naive, today_local

logger = logging.getLogger("uvicorn.error")

WINDOW_DAYS = 56  # the last 8 weeks
HOLIDAY_AFTER_DAYS = 3  # more lesson-free days in a row than this is holidays (ADR-0061)
LOOKAHEAD_DAYS = 21  # how far past today the kiosk looks for the next lesson (ADR-0026)


def holidays_from_lessons(lesson_days: set[date], start: date, end: date) -> set[date]:
    """The holiday days between `start` and `end`, from the days a lesson was held.

    `lesson_days` covers `start` to `end + LOOKAHEAD_DAYS`. A gap between two lessons of more
    than HOLIDAY_AFTER_DAYS lesson-free days is holidays; so is the stretch after the last
    lesson when it already runs past that (summer). Before the first lesson we can't tell,
    so those days stay.
    """
    days = sorted(lesson_days)
    out: set[date] = set()
    for before, after in pairwise(days):
        if (after - before).days - 1 > HOLIDAY_AFTER_DAYS:
            out.update(before + timedelta(days=i) for i in range(1, (after - before).days))
    if days:
        horizon = end + timedelta(days=LOOKAHEAD_DAYS)
        if (horizon - days[-1]).days > HOLIDAY_AFTER_DAYS:
            out.update(days[-1] + timedelta(days=i) for i in range(1, (horizon - days[-1]).days + 1))
    return {d for d in out if start <= d <= end}


def school_holidays(child_id: str, start: date, end: date) -> set[date] | None:
    """The child's holiday days in the window, or None when the timetable can't tell."""
    if not timetable.provider_enabled():
        return None
    try:
        if not timetable.provider_supports_timetable() or not timetable.provider_covers_child(child_id):
            return None
        raws = timetable._get("/timetable", {
            "child_id": child_id,
            "date_from": start.isoformat(),
            "date_to": (end + timedelta(days=LOOKAHEAD_DAYS)).isoformat(),
        })
    except timetable.ProviderUnavailableError as exc:
        logger.info("Stats: no timetable for %s, holidays not left out (%s)", child_id, exc)
        return None
    held = {date.fromisoformat(r["day"]) for r in raws if not r.get("canceled")}
    if not held:
        return None
    return holidays_from_lessons(held, start, end)


def child_pace(db: Session, child_id: str, today: date | None = None) -> dict:
    """Coins kept per day over the last 8 weeks (yesterday back), holidays left out."""
    today = today or today_local()
    end = today - timedelta(days=1)
    start = today - timedelta(days=WINDOW_DAYS)
    first = (
        db.query(func.min(CoinTransaction.created_at))
        .filter(CoinTransaction.child_id == child_id)
        .scalar()
    )
    if first is not None:
        start = max(start, _local_day(first))  # a child who started recently: from their first coin
    holidays = school_holidays(child_id, start, end) if start <= end else set()
    rows = (
        db.query(CoinTransaction.amount, CoinTransaction.created_at)
        .filter(CoinTransaction.child_id == child_id,
                CoinTransaction.reason.notin_(SPENT_REASONS),
                CoinTransaction.created_at >= _utc_naive(start),
                CoinTransaction.created_at < _utc_naive(end + timedelta(days=1)))
        .all()
    )
    kept = sum(amount for amount, at in rows if _local_day(at) not in (holidays or set()))
    days = max(0, (end - start).days + 1) - len(holidays or ())
    return {
        "child": child_id,
        "start": start.isoformat(), "end": end.isoformat(),
        "days": days, "holiday_days": len(holidays or ()), "holidays_known": holidays is not None,
        "coins": kept, "per_day": round(max(0, kept) / days, 1) if days > 0 and first is not None else None,
    }


def _days(coins: int, per_day: float | None) -> int | None:
    if coins <= 0:
        return 0
    if not per_day:
        return None  # nothing kept lately: no estimate
    return math.ceil(coins / per_day)


def _reward(r: Reward, balance: int, per_day: float | None) -> dict:
    return {
        "id": r.id, "title": r.title, "owner": r.child_id, "cost": r.coin_cost,
        "days_full": _days(r.coin_cost, per_day),
        "days_left": _days(r.coin_cost - balance, per_day),
    }


def feasible(db: Session, who: str) -> dict:
    """Each account's pace and how long each reward not bought yet takes at it.

    A child keeps their own account; children sharing the family pot (ADR-0013) are one
    account, whose pace is the sum of theirs and whose rewards are the pot's and each pooled
    child's own.
    """
    ids = [c.id for c in settings.children]
    if who != FAMILY and who not in ids:
        raise LookupError(who)
    pooled = set(pooled_child_ids())
    today = today_local()
    paces = {cid: child_pace(db, cid, today) for cid in (ids if who == FAMILY else
                                                        (sorted(pooled) if who in pooled else [who]))}
    open_rewards = db.query(Reward).filter(Reward.redeemed_at.is_(None)).order_by(Reward.coin_cost).all()
    accounts = []
    for cid in ids:
        if cid in pooled or cid not in paces:
            continue
        pace = paces[cid]["per_day"]
        balance = get_balance(db, cid)
        accounts.append({
            "id": cid, "children": [cid], "per_day": pace, "balance": balance,
            "rewards": [_reward(r, balance, pace) for r in open_rewards if r.child_id == cid],
        })
    if pooled and (who == FAMILY or who in pooled):
        members = sorted(pooled)
        rates = [paces[c]["per_day"] for c in members if paces[c]["per_day"] is not None]
        pace = round(sum(rates), 1) if rates else None
        balance = get_common_balance(db)
        owners = {COMMON_BUCKET_ID, *members} if who == FAMILY else {COMMON_BUCKET_ID, who}
        accounts.append({
            "id": "pool", "children": members, "per_day": pace, "balance": balance,
            "rewards": [_reward(r, balance, pace) for r in open_rewards if r.child_id in owners],
        })
    return {"who": who, "window_days": WINDOW_DAYS, "paces": list(paces.values()), "accounts": accounts}
