"""Countdown pressure timers — a parent starts a visible on-screen countdown
("stop the tablet in 5 minutes") that costs the child coins if it isn't
acknowledged in time.

Modeled on CoinBonus/Reward's pattern: status is derived from a handful of
nullable timestamps rather than an enum, so it can never drift out of sync,
and every transition doubles as its own audit trail (ADR-0003-style, see
app/models.py::Countdown's own docstring for the full state machine).

A countdown always carries a fixed grace window (`GRACE_SECONDS`) on top of
the parent-chosen `duration_seconds` before it counts as expired — the child
watching it never sees the exact number the parent typed as the true
deadline, which keeps a "5 minutes" from ever feeling like a hair-trigger.
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CoinTransaction, Countdown
from app.services.coins import pooled_child_ids
from app.services.tasks import UnknownChildError

GRACE_SECONDS = 60

# How long a just-resolved countdown (acknowledged or penalized) keeps showing
# up in get_active_countdown_for_child() — long enough for the kiosk to render
# the outcome banner before it disappears on its own on a later poll.
RESULT_DISPLAY_SECONDS = 20


class CountdownNotFoundError(Exception):
    """No Countdown row matches this id."""


class CountdownNotOwnedError(Exception):
    """This countdown doesn't target this child (ADR-0008-style ownership check)."""


class CountdownAlreadyResolvedError(Exception):
    """Already acknowledged, cancelled, or superseded — this action no longer applies."""


class CountdownAlreadyPenalizedError(Exception):
    """The penalty was already applied once — never double-charge."""


class NoPooledChildrenError(Exception):
    """A pool-wide countdown was requested but no child is configured with coin_pool."""


def _now_naive_utc() -> datetime:
    """Matches how every timestamp column here is stored — naive, but always UTC
    wall-clock (same convention as `start_of_today_utc_naive()` in app.services.coins).
    """
    return datetime.now(UTC).replace(tzinfo=None)


def _is_unresolved(countdown: Countdown) -> bool:
    return (
        countdown.acknowledged_at is None
        and countdown.penalty_applied_at is None
        and countdown.cancelled_at is None
        and countdown.superseded_at is None
    )


def _child_is_target(countdown: Countdown, child_id: str) -> bool:
    if countdown.pool:
        child = next((c for c in settings.children if c.id == child_id), None)
        return child is not None and child.coin_pool
    return countdown.child_id == child_id


def start_countdown(
    db: Session, *, child_id: str | None, pool: bool, label: str, duration_seconds: int, penalty_coins: int
) -> Countdown:
    """Start a new countdown, superseding (not deleting) any other still-running
    countdown for the exact same target — a parent re-triggering the same
    nag just replaces the old one rather than stacking a second banner.
    """
    label = label.strip()
    if not label:
        raise ValueError("Countdown label must not be empty")
    if duration_seconds <= 0:
        raise ValueError("Countdown duration must be positive")
    if penalty_coins <= 0:
        raise ValueError("Countdown penalty must be a positive number of coins")

    if pool:
        if not pooled_child_ids():
            raise NoPooledChildrenError
        child_id = None
    else:
        if not child_id or not any(c.id == child_id for c in settings.children):
            raise UnknownChildError(child_id)

    superseded = (
        db.query(Countdown)
        .filter(
            Countdown.pool.is_(pool),
            Countdown.child_id == child_id,
            Countdown.acknowledged_at.is_(None),
            Countdown.penalty_applied_at.is_(None),
            Countdown.cancelled_at.is_(None),
            Countdown.superseded_at.is_(None),
        )
        .all()
    )
    now = _now_naive_utc()
    for old in superseded:
        old.superseded_at = now

    countdown = Countdown(
        child_id=child_id, pool=pool, label=label,
        duration_seconds=duration_seconds, penalty_coins=penalty_coins, started_at=now,
    )
    db.add(countdown)
    db.commit()
    db.refresh(countdown)
    return countdown


def list_countdowns(db: Session) -> list[Countdown]:
    """Every countdown ever started, newest first — the admin history view."""
    return db.query(Countdown).order_by(Countdown.started_at.desc()).all()


def get_active_countdown_for_child(db: Session, child_id: str) -> Countdown | None:
    """The one countdown the kiosk should currently show this child, or None.

    That's the most recently started countdown targeting them (directly, or
    via the pool they belong to) — shown while it's still live, and for a
    short grace window after it resolves so the kiosk can display the
    outcome (ack success or penalty applied) before it disappears. A
    cancelled or superseded countdown never reappears — those are silent,
    parent-only corrections.
    """
    if not any(c.id == child_id for c in settings.children):
        raise UnknownChildError(child_id)
    in_pool = any(c.id == child_id and c.coin_pool for c in settings.children)

    # LIMIT 5 per scope, not the whole table: this is polled every few
    # seconds per child, and only ever needs to see "recent enough to still
    # matter" — the countdowns table otherwise grows unbounded (list_countdowns
    # is the admin's full, unpruned history view).
    rows = (
        db.query(Countdown)
        .filter(Countdown.child_id == child_id, Countdown.pool.is_(False))
        .order_by(Countdown.started_at.desc())
        .limit(5)
        .all()
    )
    if in_pool:
        rows += (
            db.query(Countdown)
            .filter(Countdown.pool.is_(True))
            .order_by(Countdown.started_at.desc())
            .limit(5)
            .all()
        )

    # The most recent *showable* row, not just the most recent row overall —
    # otherwise a brand-new countdown of one scope (e.g. a pool-wide one)
    # that has already resolved and aged out of its display window would
    # hide an older, still-unresolved countdown of the other scope (e.g. an
    # individual one for this same child) that's still ticking down.
    showable = [c for c in rows if _should_show(c)]
    if not showable:
        return None
    return max(showable, key=lambda c: c.started_at)


def _should_show(countdown: Countdown) -> bool:
    if _is_unresolved(countdown):
        return True
    resolved_at = countdown.acknowledged_at or countdown.penalty_applied_at
    return resolved_at is not None and _now_naive_utc() - resolved_at < timedelta(seconds=RESULT_DISPLAY_SECONDS)


def acknowledge_countdown(db: Session, child_id: str, countdown_id: int) -> Countdown:
    """Child taps to acknowledge before time runs out — no penalty, unless a
    parent later overrides it with enforce_penalty() anyway.
    """
    countdown = db.query(Countdown).filter(Countdown.id == countdown_id).first()
    if countdown is None:
        raise CountdownNotFoundError(countdown_id)
    if not _child_is_target(countdown, child_id):
        raise CountdownNotOwnedError(countdown_id)

    # Atomic claim, same idea as claim_bonus(): only succeeds if still
    # unresolved at the moment of the UPDATE, so a double-tap/retry can't
    # race past cancel/penalize/supersede happening in between.
    updated = (
        db.query(Countdown)
        .filter(
            Countdown.id == countdown_id,
            Countdown.acknowledged_at.is_(None),
            Countdown.penalty_applied_at.is_(None),
            Countdown.cancelled_at.is_(None),
            Countdown.superseded_at.is_(None),
        )
        .update({"acknowledged_at": _now_naive_utc()}, synchronize_session=False)
    )
    if updated == 0:
        raise CountdownAlreadyResolvedError(countdown_id)
    db.commit()
    db.refresh(countdown)
    return countdown


def cancel_countdown(db: Session, countdown_id: int) -> Countdown:
    """Parent aborts a countdown outright (e.g. started by mistake) — no
    penalty, and it stops showing on the kiosk immediately. Only valid while
    still unresolved; once acknowledged or penalized there's nothing left to
    call off.
    """
    countdown = db.query(Countdown).filter(Countdown.id == countdown_id).first()
    if countdown is None:
        raise CountdownNotFoundError(countdown_id)
    if not _is_unresolved(countdown):
        raise CountdownAlreadyResolvedError(countdown_id)

    countdown.cancelled_at = _now_naive_utc()
    db.commit()
    db.refresh(countdown)
    return countdown


def _apply_penalty(db: Session, countdown: Countdown, source: str) -> None:
    db.add(CoinTransaction(
        child_id=penalized_child_id(countdown), task_occurrence_id=None,
        amount=-countdown.penalty_coins, reason=countdown.label,
    ))
    countdown.penalty_applied_at = _now_naive_utc()
    countdown.penalty_source = source


def enforce_penalty(db: Session, countdown_id: int) -> Countdown:
    """Parent's manual override: apply the coin penalty right now, regardless
    of whether the child already acknowledged in time — for when a tap was
    made in anger/bad faith rather than actual compliance. Blocked only once
    the penalty has already landed (never double-charge) or the countdown was
    cancelled/superseded (nothing live left to enforce; use a direct coin
    adjustment instead if a consequence is still warranted).
    """
    countdown = db.query(Countdown).filter(Countdown.id == countdown_id).first()
    if countdown is None:
        raise CountdownNotFoundError(countdown_id)
    if countdown.penalty_applied_at is not None:
        raise CountdownAlreadyPenalizedError(countdown_id)
    if countdown.cancelled_at is not None or countdown.superseded_at is not None:
        raise CountdownAlreadyResolvedError(countdown_id)

    _apply_penalty(db, countdown, source="enforced")
    db.commit()
    db.refresh(countdown)
    return countdown


def sweep_expired_countdowns(db: Session) -> list[Countdown]:
    """Background sweep (APScheduler, see main.py): apply the penalty to any
    countdown whose full window — duration + the fixed grace period — has
    elapsed with no acknowledgement. This is what makes the penalty actually
    automatic rather than depending on the same kiosk that showed the
    countdown still being online at the exact second it expires.
    """
    now = _now_naive_utc()
    candidates = (
        db.query(Countdown)
        .filter(
            Countdown.acknowledged_at.is_(None),
            Countdown.penalty_applied_at.is_(None),
            Countdown.cancelled_at.is_(None),
            Countdown.superseded_at.is_(None),
        )
        .all()
    )
    expired = [
        c for c in candidates
        if now >= c.started_at + timedelta(seconds=c.duration_seconds + GRACE_SECONDS)
    ]
    for countdown in expired:
        _apply_penalty(db, countdown, source="timeout")
    if expired:
        db.commit()
    return expired


def penalized_child_id(countdown: Countdown) -> str:
    """Which child's ledger a penalty on this countdown actually lands on —
    the specific child, or (for a pool-wide countdown) whichever pooled child
    the row gets attributed to; get_balance()'s pooling scope means the
    family total moves by the same amount regardless of which one that is.
    """
    return countdown.child_id if not countdown.pool else pooled_child_ids()[0]
