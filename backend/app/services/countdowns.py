"""Countdown pressure timers — a parent starts a visible on-screen countdown
("stop the tablet in 5 minutes") that costs the child coins if it isn't
acknowledged in time.

Modeled on CoinBonus/Reward's pattern: status is derived from a handful of
nullable timestamps rather than an enum, so it can never drift out of sync,
and every transition doubles as its own audit trail (ADR-0003-style, see
app/models.py::Countdown's own docstring for the full state machine).

A countdown always carries a fixed grace window on top of the parent-chosen
`duration_seconds` before it counts as expired — the child watching it never
sees the exact number the parent typed as the true deadline, which keeps a
"5 minutes" from ever feeling like a hair-trigger.

Superhero flows (ADR-0047) — every countdown now has a `mode`:
- "stop" (Super stop): the timer can't be acknowledged early. Once it runs
  out, the child answers "did you really stop the whole time?" — yes means no
  penalty, no means the normal penalty; a parent who later catches a lie
  applies the cheat penalty (CHEAT_MULTIPLIER × the announced one).
- "listen" (Super j'écoute): the parent picks some of today's tasks (plus
  optional free-text ones); the countdown succeeds on its own as soon as all
  of them are ticked, and otherwise costs the penalty at the deadline.
- None: a classic countdown from before ADR-0047 — acknowledge any time.

Several countdowns can run at once, also for the same child: starting a new
one never replaces an older one.
"""
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    CoinTransaction,
    Countdown,
    SuperHeroDisabledChild,
    SuperHeroImageChoice,
    SuperStopOption,
    TaskOccurrence,
)
from app.services import history
from app.services.coins import pooled_child_ids, start_of_today_utc_naive
from app.services.tasks import UnknownChildError

GRACE_SECONDS = 60

# Super stop: once the main timer runs out, the child gets this long to answer
# "did you really stop?" — longer than the classic grace, since the child is by
# design *away* from whatever they had to stop, maybe not at the kiosk either.
# No answer in time counts as "no".
STOP_ANSWER_SECONDS = 300

MODES = ("stop", "listen")

# What a parent types on the kiosk or in Admin (a task for Super j'écoute, what to stop) is a
# few words, not a text (ADR-0067). The two apps stop at this length while typing; a longer
# one can only come from a page opened before the limit, and is cut rather than refused.
MAX_TYPED_LENGTH = 100


def _typed(text: str) -> str:
    return text.strip()[:MAX_TYPED_LENGTH].strip()

# A cheat (answering "yes I stopped", or ticking a free-text task, without
# actually doing it) costs this many times the announced penalty — the kiosk
# says so up front.
CHEAT_MULTIPLIER = 2

# How long a just-resolved countdown (acknowledged or penalized) keeps showing
# up on the kiosk — long enough to render the outcome banner before it
# disappears on its own on a later poll.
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


class SuperHeroDisabledError(Exception):
    """The kiosk asked for a superhero on a child a parent took off the kiosk picker."""


class CountdownStillRunningError(Exception):
    """A Super stop can only be answered once its timer has fully run out."""


class CountdownTasksIncompleteError(Exception):
    """A Super j'écoute only succeeds once every chosen task is ticked."""


class CountdownWrongModeError(Exception):
    """This action only applies to a different kind of countdown."""


class SuperStopOptionNotFoundError(Exception):
    """No SuperStopOption row matches this id."""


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


def _main_phase_over(countdown: Countdown) -> bool:
    return _now_naive_utc() >= countdown.started_at + timedelta(seconds=countdown.duration_seconds)


def grace_seconds_for(countdown: Countdown) -> int:
    return STOP_ANSWER_SECONDS if countdown.mode == "stop" else GRACE_SECONDS


def listen_tasks_of(countdown: Countdown) -> list[dict]:
    return json.loads(countdown.listen_tasks) if countdown.listen_tasks else []


def extra_tasks_of(countdown: Countdown) -> list[dict]:
    return json.loads(countdown.extra_tasks) if countdown.extra_tasks else []


def listen_task_status(db: Session, countdown: Countdown) -> list[dict]:
    """The chosen tasks, each with whether it's ticked right now (a parent's
    undo un-ticks it again, same as on the task list itself)."""
    tasks = listen_tasks_of(countdown)
    if not tasks:
        return []
    done_ids = {
        row.id
        for row in db.query(TaskOccurrence.id).filter(
            TaskOccurrence.id.in_([t["task_id"] for t in tasks]),
            TaskOccurrence.undone_at.is_(None),
        )
    }
    return [{**t, "done": t["task_id"] in done_ids} for t in tasks]


def all_listen_tasks_done(db: Session, countdown: Countdown) -> bool:
    return all(t["done"] for t in listen_task_status(db, countdown)) and all(
        t["done"] for t in extra_tasks_of(countdown)
    )


def start_countdown(
    db: Session, *, child_id: str | None, pool: bool, label: str, duration_seconds: int, penalty_coins: int,
    mode: str | None = None, source: str = "admin",
    listen_tasks: list[dict] | None = None, extra_tasks: list[str] | None = None,
) -> Countdown:
    """Start a new countdown. Never touches any other running countdown — two
    flows for the same child run side by side and each resolves on its own.
    """
    if mode is not None and mode not in MODES:
        raise ValueError(f"Unknown countdown mode: {mode}")
    tasks = list(listen_tasks or []) if mode == "listen" else []
    extras = [_typed(e) for e in (extra_tasks or []) if e.strip()] if mode == "listen" else []
    label = _typed(label)
    if mode == "listen":
        if not tasks and not extras:
            raise ValueError("Super j'écoute needs at least one task")
        if not label:
            label = "Super j'écoute : " + ", ".join([t["summary"] for t in tasks] + extras)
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

    # The kiosk only offers enabled children; refuse a stale or crafted request
    # too. The Admin page stays free to start one for anyone.
    if source == "kiosk":
        disabled = super_hero_disabled_child_ids(db)
        if pool:
            if all(cid in disabled for cid in pooled_child_ids()):
                raise SuperHeroDisabledError
        elif child_id in disabled:
            raise SuperHeroDisabledError

    countdown = Countdown(
        child_id=child_id, pool=pool, label=label,
        duration_seconds=duration_seconds, penalty_coins=penalty_coins, started_at=_now_naive_utc(),
        mode=mode, source=source,
        listen_tasks=json.dumps(
            [{"child_id": t["child_id"], "task_id": t["task_id"], "summary": t["summary"],
              "list_label": t.get("list_label", "")} for t in tasks]
        ) if tasks else None,
        extra_tasks=json.dumps([{"label": e, "done": False} for e in extras]) if extras else None,
    )
    db.add(countdown)
    db.commit()
    db.refresh(countdown)
    return countdown


def update_countdown(
    db: Session, countdown_id: int, *,
    label: str | None = None, duration_seconds: int | None = None, penalty_coins: int | None = None,
) -> Countdown:
    """Parent adjusts a still-running countdown — typically one started from the kiosk."""
    countdown = db.query(Countdown).filter(Countdown.id == countdown_id).first()
    if countdown is None:
        raise CountdownNotFoundError(countdown_id)
    if not _is_unresolved(countdown):
        raise CountdownAlreadyResolvedError(countdown_id)
    if label is not None:
        if not label.strip():
            raise ValueError("Countdown label must not be empty")
        countdown.label = _typed(label)
    if duration_seconds is not None:
        if duration_seconds <= 0:
            raise ValueError("Countdown duration must be positive")
        countdown.duration_seconds = duration_seconds
    if penalty_coins is not None:
        if penalty_coins <= 0:
            raise ValueError("Countdown penalty must be a positive number of coins")
        countdown.penalty_coins = penalty_coins
    db.commit()
    db.refresh(countdown)
    return countdown


def _is_current():
    """Still running, or started today: what Admin keeps open (ADR-0053)."""
    running = and_(
        Countdown.acknowledged_at.is_(None), Countdown.penalty_applied_at.is_(None),
        Countdown.cancelled_at.is_(None), Countdown.superseded_at.is_(None),
    )
    return or_(running, Countdown.started_at >= start_of_today_utc_naive())


def list_countdowns(
    db: Session, scope: str | None = None, limit: int | None = None, before_id: int | None = None,
) -> list[Countdown]:
    """Newest first. `scope` "current" (running or started today) or "history" (the rest);
    None, every countdown ever. `limit` / `before_id` page through it (ADR-0053)."""
    query = db.query(Countdown).filter(history.not_hidden(history.COUNTDOWN, Countdown.id))
    if scope == "current":
        query = query.filter(_is_current())
    elif scope == "history":
        query = query.filter(~_is_current())
    if before_id is not None:
        query = query.filter(Countdown.id < before_id)
    query = query.order_by(Countdown.id.desc()) if limit else query.order_by(
        Countdown.started_at.desc(), Countdown.id.desc()
    )
    return query.limit(limit).all() if limit else query.all()


def count_countdown_history(db: Session) -> int:
    return db.query(Countdown).filter(
        history.not_hidden(history.COUNTDOWN, Countdown.id), ~_is_current()
    ).count()


def _delete_from_history(db: Session, countdowns: list[Countdown]) -> int:
    """Off Admin's list, and the typed text gone from the database. What Stats count (that it
    ran, and how it ended) and the coins it cost stay (ADR-0067)."""
    for countdown in countdowns:
        countdown.label = ""
        countdown.listen_tasks = None
        countdown.extra_tasks = None
    deleted = history.hide(db, history.COUNTDOWN, [c.id for c in countdowns])
    db.commit()
    return deleted


def delete_countdown_from_history(db: Session, countdown_id: int) -> None:
    """One entry, today's included. One still running is called off first: no penalty."""
    countdown = db.get(Countdown, countdown_id)
    if countdown is None:
        raise CountdownNotFoundError(countdown_id)
    if _is_unresolved(countdown):
        cancel_countdown(db, countdown_id)
    _delete_from_history(db, [countdown])


def delete_countdown_history(db: Session) -> int:
    """Every finished one from before today: what the folded history shows."""
    return _delete_from_history(db, list_countdowns(db, "history"))


def _recent_rows_for_child(db: Session, child_id: str, limit: int) -> list[Countdown]:
    if not any(c.id == child_id for c in settings.children):
        raise UnknownChildError(child_id)
    in_pool = any(c.id == child_id and c.coin_pool for c in settings.children)

    # One a parent just deleted goes at once, without its last 20 seconds of result.
    visible = history.not_hidden(history.COUNTDOWN, Countdown.id)
    # LIMIT per scope, not the whole table: this is polled every few seconds
    # per child, and only ever needs "recent enough to still matter" — the
    # countdowns table otherwise grows unbounded.
    rows = (
        db.query(Countdown)
        .filter(Countdown.child_id == child_id, Countdown.pool.is_(False), visible)
        .order_by(Countdown.started_at.desc())
        .limit(limit)
        .all()
    )
    if in_pool:
        rows += (
            db.query(Countdown)
            .filter(Countdown.pool.is_(True), visible)
            .order_by(Countdown.started_at.desc())
            .limit(limit)
            .all()
        )
    return rows


def get_active_countdown_for_child(db: Session, child_id: str) -> Countdown | None:
    """The most recently started countdown the kiosk should show this child, or
    None. Kept for older kiosks — current ones use list_active_countdowns_for_child().

    Shown while still live, and for a short window after it resolves so the
    kiosk can display the outcome. A cancelled or superseded countdown never
    reappears — those are silent, parent-only corrections.
    """
    showable = [c for c in _recent_rows_for_child(db, child_id, 5) if _should_show(c)]
    if not showable:
        return None
    return max(showable, key=lambda c: c.started_at)


def list_active_countdowns_for_child(db: Session, child_id: str) -> list[Countdown]:
    """Every countdown the kiosk should currently show this child, oldest first."""
    rows = _recent_rows_for_child(db, child_id, 20)
    return sorted((c for c in rows if _should_show(c)), key=lambda c: (c.started_at, c.id))


def call_off_unseen_countdowns(db: Session, child_id: str, hidden: set[str]) -> None:
    """`child_id` just left the main kiosk: their running countdowns end without penalty. One for the
    family pot goes on while another child of the pot is still there to see it."""
    pot_seen = any(cid not in hidden for cid in pooled_child_ids())
    for countdown in list_active_countdowns_for_child(db, child_id):
        if _is_unresolved(countdown) and not (countdown.pool and pot_seen):
            cancel_countdown(db, countdown.id)


def _should_show(countdown: Countdown) -> bool:
    if _is_unresolved(countdown):
        return True
    resolved_at = countdown.acknowledged_at or countdown.penalty_applied_at
    return resolved_at is not None and _now_naive_utc() - resolved_at < timedelta(seconds=RESULT_DISPLAY_SECONDS)


def _get_owned(db: Session, child_id: str, countdown_id: int) -> Countdown:
    countdown = db.query(Countdown).filter(Countdown.id == countdown_id).first()
    if countdown is None:
        raise CountdownNotFoundError(countdown_id)
    if not _child_is_target(countdown, child_id):
        raise CountdownNotOwnedError(countdown_id)
    return countdown


def acknowledge_countdown(db: Session, child_id: str, countdown_id: int) -> Countdown:
    """Child taps to acknowledge — no penalty, unless a parent later overrides
    it with enforce_penalty() anyway.

    Super stop: only once the timer has fully run out (that tap is the child's
    "yes, I really stopped"). Super j'écoute: only once every task is ticked.
    """
    countdown = _get_owned(db, child_id, countdown_id)
    if countdown.mode == "stop" and not _main_phase_over(countdown):
        raise CountdownStillRunningError(countdown_id)
    if countdown.mode == "listen" and not all_listen_tasks_done(db, countdown):
        raise CountdownTasksIncompleteError(countdown_id)

    # Atomic claim, same idea as claim_bonus(): only succeeds if still
    # unresolved at the moment of the UPDATE, so a double-tap/retry can't
    # race past cancel/penalize happening in between.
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


def admit_not_stopped(db: Session, child_id: str, countdown_id: int) -> Countdown:
    """Super stop, once time is up: the child honestly answers "no, I didn't
    really stop" — the normal (not doubled) penalty applies right away."""
    countdown = _get_owned(db, child_id, countdown_id)
    if countdown.mode != "stop":
        raise CountdownWrongModeError(countdown_id)
    if not _main_phase_over(countdown):
        raise CountdownStillRunningError(countdown_id)
    if not _is_unresolved(countdown):
        raise CountdownAlreadyResolvedError(countdown_id)
    _apply_penalty(db, countdown, source="admitted")
    db.commit()
    db.refresh(countdown)
    return countdown


def tick_extra_task(db: Session, child_id: str, countdown_id: int, index: int) -> Countdown:
    """Super j'écoute: the child ticks one of the parent's free-text tasks
    (those have no Google task behind them, so they're ticked on the banner)."""
    countdown = _get_owned(db, child_id, countdown_id)
    if countdown.mode != "listen":
        raise CountdownWrongModeError(countdown_id)
    if not _is_unresolved(countdown):
        raise CountdownAlreadyResolvedError(countdown_id)
    extras = extra_tasks_of(countdown)
    if not 0 <= index < len(extras):
        raise CountdownNotFoundError(countdown_id)
    extras[index]["done"] = True
    countdown.extra_tasks = json.dumps(extras)
    if all_listen_tasks_done(db, countdown):
        countdown.acknowledged_at = _now_naive_utc()
    db.commit()
    db.refresh(countdown)
    return countdown


def cancel_countdown(db: Session, countdown_id: int) -> Countdown:
    """Parent aborts a countdown outright (e.g. started by mistake) — no
    penalty, and it stops showing on the kiosk immediately. Only valid while
    still unresolved.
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


def _apply_penalty(db: Session, countdown: Countdown, source: str, multiplier: int = 1) -> None:
    coins = countdown.penalty_coins * multiplier
    reason = countdown.label if multiplier == 1 else f"{countdown.label} (triche ×{multiplier})"
    db.add(CoinTransaction(
        child_id=penalized_child_id(countdown), task_occurrence_id=None,
        amount=-coins, reason=reason,
    ))
    countdown.penalty_applied_at = _now_naive_utc()
    countdown.penalty_source = source
    countdown.applied_penalty_coins = coins


def enforce_penalty(db: Session, countdown_id: int, cheat: bool = False) -> Countdown:
    """Parent's manual override: apply the coin penalty right now, regardless
    of whether the child already acknowledged — for a tap made in bad faith.
    With `cheat=True` it costs CHEAT_MULTIPLIER × the penalty (the child was
    caught lying). Blocked once a penalty already landed (never double-charge)
    or the countdown was cancelled/superseded.
    """
    countdown = db.query(Countdown).filter(Countdown.id == countdown_id).first()
    if countdown is None:
        raise CountdownNotFoundError(countdown_id)
    if countdown.penalty_applied_at is not None:
        raise CountdownAlreadyPenalizedError(countdown_id)
    if countdown.cancelled_at is not None or countdown.superseded_at is not None:
        raise CountdownAlreadyResolvedError(countdown_id)

    if cheat:
        _apply_penalty(db, countdown, source="cheat", multiplier=CHEAT_MULTIPLIER)
    else:
        _apply_penalty(db, countdown, source="enforced")
    db.commit()
    db.refresh(countdown)
    return countdown


def sweep_expired_countdowns(db: Session) -> list[Countdown]:
    """Background sweep (APScheduler, see main.py), every few seconds:
    - a Super j'écoute whose tasks are all ticked succeeds on its own;
    - any countdown whose full window (duration + grace) has elapsed with no
      acknowledgement gets its penalty — automatic, never depending on the
      kiosk being online at that exact second.
    Returns the countdowns that were penalized.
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
    changed = False
    expired = []
    for c in candidates:
        if c.mode == "listen" and all_listen_tasks_done(db, c):
            c.acknowledged_at = now
            changed = True
            continue
        if now >= c.started_at + timedelta(seconds=c.duration_seconds + grace_seconds_for(c)):
            _apply_penalty(db, c, source="timeout")
            expired.append(c)
            changed = True
    if changed:
        db.commit()
    return expired


def penalized_child_id(countdown: Countdown) -> str:
    """Which child's ledger a penalty on this countdown actually lands on —
    the specific child, or (for a pool-wide countdown) whichever pooled child
    the row gets attributed to; get_balance()'s pooling scope means the
    family total moves by the same amount regardless of which one that is.
    """
    return countdown.child_id if not countdown.pool else pooled_child_ids()[0]


# ─── Super stop options (admin-curated "things to stop", per child) ─────────


def list_super_stop_options(db: Session, child_id: str | None = None) -> list[SuperStopOption]:
    q = db.query(SuperStopOption)
    if child_id is not None:
        q = q.filter(SuperStopOption.child_id == child_id)
    return q.order_by(SuperStopOption.child_id, SuperStopOption.label).all()


def create_super_stop_option(db: Session, child_id: str, label: str) -> SuperStopOption:
    if not any(c.id == child_id for c in settings.children):
        raise UnknownChildError(child_id)
    label = label.strip()
    if not label:
        raise ValueError("Label must not be empty")
    option = SuperStopOption(child_id=child_id, label=label)
    db.add(option)
    db.commit()
    db.refresh(option)
    return option


def delete_super_stop_option(db: Session, option_id: int) -> None:
    option = db.query(SuperStopOption).filter(SuperStopOption.id == option_id).first()
    if option is None:
        raise SuperStopOptionNotFoundError(option_id)
    db.delete(option)
    db.commit()


# ─── Which children the kiosk's superhero picker offers ─────────────────────


def super_hero_disabled_child_ids(db: Session) -> set[str]:
    return {row.child_id for row in db.query(SuperHeroDisabledChild).all()}


def set_super_hero_enabled(db: Session, child_id: str, enabled: bool) -> bool:
    """Offer (or stop offering) `child_id` on the kiosk's superhero picker."""
    if not any(c.id == child_id for c in settings.children):
        raise UnknownChildError(child_id)
    row = db.get(SuperHeroDisabledChild, child_id)
    if enabled and row is not None:
        db.delete(row)
    elif not enabled and row is None:
        db.add(SuperHeroDisabledChild(child_id=child_id))
    db.commit()
    return enabled


# ─── Which picture each child's superheroes show (ADR-0047 addendum) ────────

# The images a parent can pick per mode; the first one is the default. The
# kiosk (SuperHero.tsx) and Admin (incentives.tsx) map these ids to files.
SUPER_HERO_IMAGES: dict[str, list[str]] = {
    "stop": ["super-stop"],
    "listen": ["super-listen", "super-elephant"],
}
NO_IMAGE = "none"  # text-only banner


class UnknownSuperHeroImageError(Exception):
    """The image id isn't offered for that mode."""


def super_hero_images(db: Session) -> dict[str, dict[str, str]]:
    """{child_id: {"stop": image, "listen": image}} for every configured child,
    defaults filled in — what /config hands to the kiosk and Admin."""
    chosen = {(r.child_id, r.mode): r.image for r in db.query(SuperHeroImageChoice).all()}
    return {
        c.id: {mode: chosen.get((c.id, mode), images[0]) for mode, images in SUPER_HERO_IMAGES.items()}
        for c in settings.children
    }


def set_super_hero_image(db: Session, child_id: str, mode: str, image: str) -> str:
    """Pick `image` (or NO_IMAGE) for `child_id`'s `mode` superhero."""
    if not any(c.id == child_id for c in settings.children):
        raise UnknownChildError(child_id)
    if mode not in SUPER_HERO_IMAGES or (image != NO_IMAGE and image not in SUPER_HERO_IMAGES[mode]):
        raise UnknownSuperHeroImageError(image)
    row = db.get(SuperHeroImageChoice, (child_id, mode))
    if row is None:
        db.add(SuperHeroImageChoice(child_id=child_id, mode=mode, image=image))
    else:
        row.image = image
    db.commit()
    return image
