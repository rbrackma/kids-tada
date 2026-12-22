"""Family stats over time (ADR-0064, step 2): what Admin's 📊 Stats shows, worked out on the NAS
from Kids-TaDa's own history. Nothing here writes anything.

One view = a **period** (week, month, school year, calendar year) and a **child** or the whole
**family**, with the same figures for the previous period next to it. Every figure follows the
house rules: undos count as undone, coins lost are shown apart from coins earned (never
netted), and a figure that needs a record introduced by ADR-0064 says from when it is recorded
(`recorded_since`) instead of showing zero for the time before.

Timestamps in the database are naive UTC (SQLite's CURRENT_TIMESTAMP, ADR-0016); periods are
household-local days (TIMEZONE), converted at the edges.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    CoinBonus,
    CoinTransaction,
    Countdown,
    DocumentFilingAward,
    GradeAcknowledgement,
    HomeworkCompletion,
    PlayTimeDay,
    RewardPurchase,
    ScreenTimeReward,
    TaskDayCount,
    TaskOccurrence,
)
from app.services.coins import get_balance, get_common_balance, pooled_child_ids
from app.services.screen_time import reward_status

PeriodKind = Literal["week", "month", "school_year", "year"]
PERIODS: tuple[str, ...] = ("week", "month", "school_year", "year")
FAMILY = "family"
# The school year starts on 1 September here (France and most German Länder start around
# then); a figure by school year is Sept-Aug.
SCHOOL_YEAR_START_MONTH = 9

# Where earned coins come from, by ledger reason. A reason's undo counts against it, so an undone
# task or a revoked bonus disappears from what was earned, like everywhere else in Kids-TaDa.
EARNED_SOURCES: dict[str, tuple[str, ...]] = {
    "tasks": ("task_completion", "task_undo"),
    "homework": ("homework_completion", "homework_undo", "homework_undo_upstream"),
    "ahead": ("homework_ahead",),
    "grades": ("grade_acknowledgement",),
    "scans": ("document_filing",),
    "bonus": ("bonus", "bonus_revoked"),
}
SPENT_REASONS = ("reward_redeemed", "reward_redeemed_undo")
KNOWN_REASONS = {r for reasons in EARNED_SOURCES.values() for r in reasons} | set(SPENT_REASONS)
# Anything else is a parent's direct adjustment (`admin_adjustment` or the parent's own words) or
# a countdown penalty (its reason is the countdown's label): positive rows count as earned
# ("adjustments"), negative rows as lost.


@dataclass(frozen=True)
class Period:
    kind: str
    start: date  # first day, inclusive
    end: date  # last day, inclusive

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


def period_containing(kind: str, day: date) -> Period:
    if kind == "week":
        start = day - timedelta(days=day.weekday())
        return Period(kind, start, start + timedelta(days=6))
    if kind == "month":
        start = day.replace(day=1)
        next_month = (start + timedelta(days=32)).replace(day=1)
        return Period(kind, start, next_month - timedelta(days=1))
    if kind == "year":
        return Period(kind, date(day.year, 1, 1), date(day.year, 12, 31))
    if kind == "school_year":
        first_year = day.year if day.month >= SCHOOL_YEAR_START_MONTH else day.year - 1
        return Period(kind, date(first_year, SCHOOL_YEAR_START_MONTH, 1),
                      date(first_year + 1, SCHOOL_YEAR_START_MONTH, 1) - timedelta(days=1))
    raise ValueError(f"Unknown period {kind!r}")


def previous_period(period: Period) -> Period:
    return period_containing(period.kind, period.start - timedelta(days=1))


def today_local() -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


def _utc_naive(day: date) -> datetime:
    """Local midnight at the start of `day`, as the naive UTC the database stores."""
    local = datetime.combine(day, time(0, 0), tzinfo=ZoneInfo(settings.timezone))
    return local.astimezone(UTC).replace(tzinfo=None)


def _local_day(value: datetime) -> date:
    aware = value if value.tzinfo else value.replace(tzinfo=UTC)
    return aware.astimezone(ZoneInfo(settings.timezone)).date()


def _bounds(period: Period) -> tuple[datetime, datetime]:
    return _utc_naive(period.start), _utc_naive(period.end + timedelta(days=1))


def _child_ids(who: str) -> list[str]:
    ids = [c.id for c in settings.children]
    if who == FAMILY:
        return ids
    if who not in ids:
        raise LookupError(who)
    return [who]


def _buckets(period: Period) -> list[tuple[date, date]]:
    """The coin-rate line's points: days for a week, weeks for a month, months for a year."""
    if period.kind == "week":
        return [(d, d) for d in (period.start + timedelta(days=i) for i in range(7))]
    if period.kind == "month":
        out, start = [], period.start
        while start <= period.end:
            end = min(start + timedelta(days=6 - start.weekday()), period.end)
            out.append((start, end))
            start = end + timedelta(days=1)
        return out
    out, start = [], period.start
    while start <= period.end:
        end = period_containing("month", start).end
        out.append((start, min(end, period.end)))
        start = end + timedelta(days=1)
    return out


def _coins(db: Session, ids: list[str], period: Period) -> dict:
    lo, hi = _bounds(period)
    rows = (
        db.query(CoinTransaction.reason, CoinTransaction.amount, CoinTransaction.created_at)
        .filter(CoinTransaction.child_id.in_(ids), CoinTransaction.created_at >= lo, CoinTransaction.created_at < hi)
        .all()
    )
    by_source: dict[str, int] = {source: 0 for source in EARNED_SOURCES} | {"adjustments": 0}
    lost = spent = 0
    earned_by_day: dict[date, int] = defaultdict(int)
    for reason, amount, created_at in rows:
        source = next((s for s, reasons in EARNED_SOURCES.items() if reason in reasons), None)
        if source is not None:
            by_source[source] += amount
            earned_by_day[_local_day(created_at)] += amount
        elif reason in SPENT_REASONS:
            spent -= amount
        elif amount > 0:
            by_source["adjustments"] += amount
            earned_by_day[_local_day(created_at)] += amount
        else:
            lost -= amount
    # A period can end with more undos than awards for a source (an undo of last period's tick).
    by_source = {k: max(0, v) for k, v in by_source.items()}
    earned = sum(by_source.values())
    # A period still running counts only the days so far, or "a day" would shrink every morning.
    days_so_far = max(1, (min(period.end, today_local()) - period.start).days + 1) if period.start <= today_local() else period.days
    rate = []
    for start, end in _buckets(period):
        days = max(1, (min(end, today_local()) - start).days + 1) if start <= today_local() else (end - start).days + 1
        value = sum(v for d, v in earned_by_day.items() if start <= d <= end)
        rate.append({"start": start.isoformat(), "end": end.isoformat(), "earned": max(0, value),
                     "per_day": round(max(0, value) / days, 1)})
    return {
        "earned": earned, "by_source": by_source, "lost": lost, "spent": max(0, spent),
        "per_day": round(earned / days_so_far, 1), "rate": rate,
    }


def _purchases(db: Session, ids: list[str], who: str, period: Period) -> list[dict]:
    lo, hi = _bounds(period)
    q = db.query(RewardPurchase).filter(
        RewardPurchase.purchased_at >= lo, RewardPurchase.purchased_at < hi, RewardPurchase.undone_at.is_(None),
    )
    # A child's view: rewards from their own list. The common bucket's are the family's.
    q = q.filter(RewardPurchase.owner_id == who) if who != FAMILY else q.filter(RewardPurchase.child_id.in_(ids))
    return [
        {"date": _local_day(p.purchased_at).isoformat(), "title": p.title, "coins": p.coin_cost, "owner": p.owner_id}
        for p in q.order_by(RewardPurchase.purchased_at).all()
    ]


def _bonuses(db: Session, ids: list[str], period: Period) -> dict:
    lo, hi = _bounds(period)
    rows = (
        db.query(CoinBonus)
        .filter(CoinBonus.child_id.in_(ids), CoinBonus.created_at >= lo, CoinBonus.created_at < hi,
                CoinBonus.revoked_at.is_(None))
        .order_by(CoinBonus.created_at)
        .all()
    )
    return {
        "count": len(rows), "coins": sum(b.amount for b in rows),
        "messages": [{"date": _local_day(b.created_at).isoformat(), "child": b.child_id, "coins": b.amount,
                      "message": b.message} for b in rows if b.message],
    }


def _screen_time(db: Session, ids: list[str], period: Period) -> dict:
    rows = (
        db.query(ScreenTimeReward)
        .filter(ScreenTimeReward.child_id.in_(ids), ScreenTimeReward.reward_date >= period.start,
                ScreenTimeReward.reward_date <= period.end)
        .all()
    )
    by_status: dict[str, int] = defaultdict(int)
    by_provider: dict[str, int] = defaultdict(int)
    steam_earned_by_day: dict[date, int] = defaultdict(int)
    earned = 0
    # One reward given in several places at once (15 min of Windows and of Steam, ADR-0066) is
    # 15 minutes of play, not 30: the total counts its largest part. Each provider keeps its own.
    bundles: dict[tuple[str, date], int] = {}
    # Per status too: two parts granted together are not twice the time.
    bundles_by_status: dict[tuple[str, date, str], int] = {}
    for r in rows:
        status = reward_status(r)
        if r.bundle_id is None:
            by_status[status] += r.minutes
        else:
            status_key = (r.bundle_id, r.reward_date, status)
            bundles_by_status[status_key] = max(bundles_by_status.get(status_key, 0), r.minutes)
        if status == "revoked":  # withdrawn the same day: the list was no longer finished
            continue
        if r.bundle_id is None:
            earned += r.minutes
        else:
            key = (r.bundle_id, r.reward_date)
            bundles[key] = max(bundles.get(key, 0), r.minutes)
        by_provider[r.provider] += r.minutes
        if r.provider == "steam":
            steam_earned_by_day[r.reward_date] += r.minutes
    earned += sum(bundles.values())
    for (_, _, status), minutes in bundles_by_status.items():
        by_status[status] += minutes
    played_rows = (
        db.query(PlayTimeDay)
        .filter(PlayTimeDay.child_id.in_(ids), PlayTimeDay.day >= period.start, PlayTimeDay.day <= period.end)
        .all()
    )
    played: dict[str, int] = defaultdict(int)
    steam_played_by_day: dict[date, int] = defaultdict(int)
    for p in played_rows:
        played[p.provider] += p.minutes
        if p.provider == "steam":
            steam_played_by_day[p.day] += p.minutes
    # Time used next to time earned (ADR-0064 step 3). Steam only: Family Link's usage can't be
    # read yet (open question 2), so earned is Steam's too, or the two wouldn't compare. Played
    # is all of a day's Steam play, the time a child had anyway included, not just the reward.
    steam = []
    for start, end in _buckets(period):
        steam.append({
            "start": start.isoformat(), "end": end.isoformat(),
            "earned": sum(m for d, m in steam_earned_by_day.items() if start <= d <= end),
            "played": sum(m for d, m in steam_played_by_day.items() if start <= d <= end),
        })
    return {"earned": earned, "by_provider": dict(by_provider), "by_status": dict(by_status),
            "played": dict(played), "played_total": sum(played.values()), "steam": steam}


def _tasks(db: Session, ids: list[str], period: Period) -> dict:
    done = (
        db.query(func.count(TaskOccurrence.id))
        .filter(TaskOccurrence.child_id.in_(ids), TaskOccurrence.undone_at.is_(None),
                TaskOccurrence.occurrence_date >= period.start, TaskOccurrence.occurrence_date <= period.end)
        .scalar()
    )
    counts = (
        db.query(TaskDayCount)
        .filter(TaskDayCount.child_id.in_(ids), TaskDayCount.day >= period.start, TaskDayCount.day <= period.end)
        .all()
    )
    lists: dict[tuple[str, str], dict] = {}
    for c in counts:
        entry = lists.setdefault((c.child_id, c.list_id), {"child": c.child_id, "label": c.label, "days": 0,
                                                           "total": 0, "done": 0, "full_days": 0})
        entry["label"] = c.label  # the latest name
        entry["days"] += 1
        entry["total"] += c.tasks_total
        entry["done"] += c.tasks_done
        entry["full_days"] += 1 if c.tasks_total and c.tasks_done >= c.tasks_total else 0
    return {"done": done or 0, "lists": sorted(lists.values(), key=lambda e: (e["child"], e["label"]))}


def _countdowns(db: Session, ids: list[str], period: Period) -> dict:
    lo, hi = _bounds(period)
    pooled = set(pooled_child_ids())
    rows = db.query(Countdown).filter(Countdown.started_at >= lo, Countdown.started_at < hi).all()
    out = {"started": 0, "in_time": 0, "penalised": 0, "cancelled": 0}
    for c in rows:
        if c.superseded_at is not None:
            continue  # replaced by a new countdown, which counts instead
        mine = (c.child_id in ids) if not c.pool else bool(pooled & set(ids))
        if not mine:
            continue
        out["started"] += 1
        if c.cancelled_at is not None:
            out["cancelled"] += 1
        elif c.penalty_applied_at is not None:
            out["penalised"] += 1
        elif c.acknowledged_at is not None:
            out["in_time"] += 1
    return out


def _school(db: Session, ids: list[str], period: Period) -> dict:
    lo, hi = _bounds(period)
    homework = (
        db.query(HomeworkCompletion)
        .filter(HomeworkCompletion.child_id.in_(ids), HomeworkCompletion.undone_at.is_(None),
                HomeworkCompletion.completed_at >= lo, HomeworkCompletion.completed_at < hi)
        .all()
    )
    grades = (
        db.query(func.count(GradeAcknowledgement.id))
        .filter(GradeAcknowledgement.child_id.in_(ids), GradeAcknowledgement.acknowledged_at >= lo,
                GradeAcknowledgement.acknowledged_at < hi)
        .scalar()
    )
    scans = (
        db.query(func.count(DocumentFilingAward.id))
        .filter(DocumentFilingAward.child_id.in_(ids), DocumentFilingAward.awarded_at >= lo,
                DocumentFilingAward.awarded_at < hi)
        .scalar()
    )
    return {"homework": len(homework), "ahead": sum(1 for h in homework if h.ahead_of_horizon),
            "grades": grades or 0, "scans": scans or 0}


def _figures(db: Session, ids: list[str], who: str, period: Period) -> dict:
    return {
        "period": {"kind": period.kind, "start": period.start.isoformat(), "end": period.end.isoformat(),
                   "days": period.days},
        "coins": _coins(db, ids, period),
        "purchases": _purchases(db, ids, who, period),
        "bonuses": _bonuses(db, ids, period),
        "screen_time": _screen_time(db, ids, period),
        "tasks": _tasks(db, ids, period),
        "countdowns": _countdowns(db, ids, period),
        "school": _school(db, ids, period),
    }


def _first_day(db: Session, column) -> str | None:
    value = db.query(func.min(column)).scalar()
    if value is None:
        return None
    return (value if isinstance(value, date) and not isinstance(value, datetime) else _local_day(value)).isoformat()


def recorded_since(db: Session) -> dict:
    """The first day each ADR-0064 record has data: before it, a figure is "not recorded yet"."""
    return {
        "purchases": _first_day(db, RewardPurchase.purchased_at),
        "task_counts": _first_day(db, TaskDayCount.day),
        "play_time": _first_day(db, PlayTimeDay.day),
    }


def _unspent(db: Session, who: str) -> dict:
    """Coins sitting unspent right now: the child's balance, or each balance and the pot."""
    if who != FAMILY:
        return {"balance": get_balance(db, who)}
    pooled = set(pooled_child_ids())
    out = {c.id: get_balance(db, c.id) for c in settings.children if c.id not in pooled}
    if pooled:
        out["pool"] = get_common_balance(db)
    return {"balance": sum(out.values()), "by_account": out}


def stats(db: Session, who: str, kind: str, day: date | None = None) -> dict:
    if kind not in PERIODS:
        raise ValueError(kind)
    ids = _child_ids(who)
    period = period_containing(kind, day or today_local())
    previous = previous_period(period)
    today = today_local()
    if period.start <= today < period.end:
        # A period still running is compared with the same number of days of the one before
        # (1-20 December with 1-20 November), not with all of it.
        so_far = (today - period.start).days
        previous = Period(previous.kind, previous.start, min(previous.end, previous.start + timedelta(days=so_far)))
    return {
        "who": who,
        "current": _figures(db, ids, who, period),
        "previous": _figures(db, ids, who, previous),
        "partial": previous.end < previous_period(period).end,
        "unspent": _unspent(db, who),
        "recorded_since": recorded_since(db),
    }


def csv_rows(data: dict) -> list[list]:
    """The same figures as a flat table for a spreadsheet: one metric per row, this period and
    the previous one side by side."""
    cur, prev = data["current"], data["previous"]
    rows: list[list] = [["metric", f"{cur['period']['start']}..{cur['period']['end']}",
                         f"{prev['period']['start']}..{prev['period']['end']}"]]

    def add(name, getter):
        rows.append([name, getter(cur), getter(prev)])

    add("coins_earned", lambda f: f["coins"]["earned"])
    for source in (*EARNED_SOURCES, "adjustments"):
        add(f"coins_earned_{source}", lambda f, s=source: f["coins"]["by_source"][s])
    add("coins_lost", lambda f: f["coins"]["lost"])
    add("coins_spent", lambda f: f["coins"]["spent"])
    add("coins_per_day", lambda f: f["coins"]["per_day"])
    add("rewards_bought", lambda f: len(f["purchases"]))
    add("bonuses_given", lambda f: f["bonuses"]["count"])
    add("bonus_coins", lambda f: f["bonuses"]["coins"])
    add("screen_time_earned_minutes", lambda f: f["screen_time"]["earned"])
    add("play_time_minutes", lambda f: f["screen_time"]["played_total"])
    add("steam_earned_minutes", lambda f: f["screen_time"]["by_provider"].get("steam", 0))
    add("tasks_done", lambda f: f["tasks"]["done"])
    add("countdowns_started", lambda f: f["countdowns"]["started"])
    add("countdowns_in_time", lambda f: f["countdowns"]["in_time"])
    add("countdowns_penalised", lambda f: f["countdowns"]["penalised"])
    add("homework_ticked", lambda f: f["school"]["homework"])
    add("homework_ahead", lambda f: f["school"]["ahead"])
    add("grades_rewarded", lambda f: f["school"]["grades"])
    add("scans_filed", lambda f: f["school"]["scans"])
    for p in cur["purchases"]:
        rows.append([f"reward {p['date']}: {p['title']}", p["coins"], ""])
    return rows
