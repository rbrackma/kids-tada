"""Screen-time rewards (ADR-0046) — earned by finishing a whole Google Tasks list.

A parent sets a rule: "when every task of this child's list *X* is done today, the child
earns *N* minutes on device *D* (optionally on app *A*)". The list is the same group the
kiosk draws as one section: it is shown on the weekdays its DAYCODE title says
(ADR-0019), and its tasks carry their own times (ADR-0009). "Every task done today" uses
exactly the same rule as the kiosk's `sectionAllDone`: the list has at least one task
today, and each of them has a local completion for today (ADR-0003).

Each rule names the **provider** the time is granted in — Google Family Link today, others
such as Steam later (`INCENTIVE_PROVIDERS` below). Claiming a reward always lands it in
Admin's "to grant" list first (step 1); for a provider with `automatic=True` and its module
reachable, `attempt_automatic_grant` then tries to grant it for real (step 3) and, only on
success, marks it granted immediately. Unlike the homework provider call, nothing here is
ever allowed to block or fail the claim itself — a grant that fails for any reason (module
not configured, unreachable, or Google rejecting the call) simply leaves the reward
claimed-but-not-granted, exactly as if step 3 did not exist: "the child is never denied a
reward because Google changed something."

When rewards are created or withdrawn: `sync_rewards` compares today's lists with the
active rules. It runs after a task completion or an undo, and on every kiosk/Admin poll of
today's tasks, so a list that becomes complete in any way (including a parent deleting the
last pending task in Google Tasks) is noticed within one poll.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import ScreenTimeReward, ScreenTimeRule
from app.services.task_provider import ProviderTask, TaskGroup
from app.utils import make_occurrence_id

logger = logging.getLogger("uvicorn.error")

MAX_MINUTES = 600
MAX_TEXT_LENGTH = 80
# How far back Admin's reward history goes. Long enough to catch a reward claimed on
# Friday evening and granted on Monday.
ADMIN_HISTORY_DAYS = 14
# Longer than homework's provider calls (8s): a grant can mean two sequential real
# Google API calls inside the familylink module (read the app's current limit, then
# write the new one), each of which can itself take a few seconds. Still bounded,
# because the child is waiting on the kiosk for this to finish either way.
FAMILYLINK_TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class IncentiveProvider:
    """A system screen time is granted in: a name, the words Admin uses for a rule's two
    free-text fields, and whether Kids-TaDa can grant the time itself."""

    id: str
    label: str
    # Admin's labels for ScreenTimeRule.device and ScreenTimeRule.app under this provider.
    target_label: str
    item_label: str
    # Whether an automatic-grant attempt is even worth making for this provider
    # (ADR-0046 step 3) — the actual attempt still no-ops gracefully if the
    # provider's own module isn't configured or reachable; this flag just says
    # "this provider has a module at all" (Steam, when it arrives, won't).
    automatic: bool = False


# Adding a provider here (Steam next) is all it takes for Admin to offer it.
INCENTIVE_PROVIDERS: dict[str, IncentiveProvider] = {
    p.id: p
    for p in (
        IncentiveProvider(
            id="family_link", label="Google Family Link",
            target_label="Appareil", item_label="Application",
            automatic=True,
        ),
    )
}
DEFAULT_PROVIDER = "family_link"


class UnknownProviderError(Exception):
    """No entry in INCENTIVE_PROVIDERS has this id."""


class RuleNotFoundError(Exception):
    """No ScreenTimeRule row matches this id."""


class UnknownTaskListError(Exception):
    """This list is not one of the child's own Google Tasks lists."""


class ScreenTimeRewardNotFoundError(Exception):
    """No ScreenTimeReward row matches this id."""


class ScreenTimeRewardNotOwnedError(Exception):
    """This reward belongs to a different child (ADR-0008-style ownership check)."""


class ScreenTimeRewardUnavailableError(Exception):
    """Already claimed, revoked, from another day — or, for a grant, not claimed yet or
    already granted."""


# ─── Rules (Admin) ────────────────────────────────────────────────────────────


def _clean_text(value: str | None, field: str, required: bool) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned:
        if required:
            raise ValueError(f"{field} is required")
        return None
    if len(cleaned) > MAX_TEXT_LENGTH:
        raise ValueError(f"{field} must be at most {MAX_TEXT_LENGTH} characters")
    return cleaned


def _check_minutes(minutes: int) -> None:
    if not 1 <= minutes <= MAX_MINUTES:
        raise ValueError(f"minutes must be between 1 and {MAX_MINUTES}")


def create_rule(
    db: Session, child_id: str, groups: list[TaskGroup], task_list_id: str,
    device: str, app: str | None, minutes: int, provider: str = DEFAULT_PROVIDER,
    family_link_device_id: str | None = None, family_link_app_package: str | None = None,
) -> ScreenTimeRule:
    """`groups` is the child's own lists, as the task provider sees them right now — the
    list must be one of them, so a rule can never point at another child's list
    (ADR-0008). The label is copied from there, not trusted from the request.

    `family_link_device_id`/`family_link_app_package` are the real ids, when the rule
    was created by picking from the live catalog dropdown instead of typing a label --
    optional, and otherwise unused (the free-text device/app stay as-is either way)."""
    if provider not in INCENTIVE_PROVIDERS:
        raise UnknownProviderError(provider)
    group = next((g for g in groups if g.id == task_list_id), None)
    if group is None:
        raise UnknownTaskListError(task_list_id)
    _check_minutes(minutes)
    rule = ScreenTimeRule(
        child_id=child_id, provider=provider, task_list_id=group.id, task_list_label=group.label,
        device=_clean_text(device, "device", required=True),
        app=_clean_text(app, "app", required=False),
        family_link_device_id=family_link_device_id or None,
        family_link_app_package=family_link_app_package or None,
        minutes=minutes, active=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def list_rules(db: Session) -> list[ScreenTimeRule]:
    return db.query(ScreenTimeRule).order_by(ScreenTimeRule.child_id, ScreenTimeRule.id).all()


def update_rule(
    db: Session, rule_id: int, device: str, app: str | None, minutes: int, active: bool,
    family_link_device_id: str | None = None, family_link_app_package: str | None = None,
) -> ScreenTimeRule:
    """Changes apply to rewards earned from now on. A reward already earned today keeps
    the minutes it was earned with, except that switching the rule off withdraws an
    unclaimed one (see `_withdraw_pending_today`)."""
    rule = db.get(ScreenTimeRule, rule_id)
    if rule is None:
        raise RuleNotFoundError(rule_id)
    _check_minutes(minutes)
    rule.device = _clean_text(device, "device", required=True)
    rule.app = _clean_text(app, "app", required=False)
    rule.family_link_device_id = family_link_device_id or None
    rule.family_link_app_package = family_link_app_package or None
    rule.minutes = minutes
    rule.active = active
    if not active:
        _withdraw_pending_today(db, rule.id)
    db.commit()
    db.refresh(rule)
    return rule


def delete_rule(db: Session, rule_id: int) -> None:
    """Rewards already earned keep their own copy of the rule, so history survives."""
    rule = db.get(ScreenTimeRule, rule_id)
    if rule is None:
        raise RuleNotFoundError(rule_id)
    _withdraw_pending_today(db, rule.id)
    db.delete(rule)
    db.commit()


def _withdraw_pending_today(db: Session, rule_id: int) -> None:
    from app.services.tasks import _today_local

    (
        db.query(ScreenTimeReward)
        .filter(
            ScreenTimeReward.rule_id == rule_id,
            ScreenTimeReward.reward_date == _today_local(),
            ScreenTimeReward.claimed_at.is_(None),
            ScreenTimeReward.revoked_at.is_(None),
        )
        .update({"revoked_at": datetime.now(UTC)}, synchronize_session=False)
    )


def has_active_rules(db: Session, child_id: str) -> bool:
    return (
        db.query(ScreenTimeRule.id)
        .filter(ScreenTimeRule.child_id == child_id, ScreenTimeRule.active.is_(True))
        .first()
        is not None
    )


# ─── Earning ──────────────────────────────────────────────────────────────────


def completed_lists(
    provider_tasks: list[ProviderTask], completed_occurrence_ids: set[str], today: date,
) -> set[str]:
    """The ids of today's lists whose every task is done today.

    `provider_tasks` is what the provider lists for today, so a list whose DAYCODE does
    not include today has no tasks here and can never count as complete.

    >>> from app.services.task_provider import ProviderTask
    >>> tasks = [ProviderTask("a", "A", "Matin", "L1"), ProviderTask("b", "B", "Matin", "L1"),
    ...          ProviderTask("c", "C", "Soir", "L2")]
    >>> day = date(2026, 10, 28)
    >>> sorted(completed_lists(tasks, {"a_2026-10-28", "b_2026-10-28"}, day))
    ['L1']
    >>> sorted(completed_lists(tasks, {"a_2026-10-28"}, day))
    []
    """
    occurrences_by_list: dict[str, list[str]] = defaultdict(list)
    for task in provider_tasks:
        occurrences_by_list[task.section_id].append(make_occurrence_id(task.id, today.isoformat()))
    return {
        list_id
        for list_id, occurrence_ids in occurrences_by_list.items()
        if occurrence_ids and all(o in completed_occurrence_ids for o in occurrence_ids)
    }


def sync_rewards(
    db: Session, child_id: str, today: date,
    provider_tasks: list[ProviderTask], completed_occurrence_ids: set[str],
) -> None:
    """Brings today's rewards in line with today's lists, for one child. Idempotent.

    * A rule whose list is complete gets its reward for today (created, or brought back
      if it had been withdrawn and was never claimed).
    * A rule whose list is no longer complete has its unclaimed reward withdrawn.
    * A claimed reward is never touched: the child already asked for it.
    """
    rules = (
        db.query(ScreenTimeRule)
        .filter(ScreenTimeRule.child_id == child_id, ScreenTimeRule.active.is_(True))
        .all()
    )
    if not rules:
        return

    done = completed_lists(provider_tasks, completed_occurrence_ids, today)
    label_by_list = {t.section_id: t.section_label for t in provider_tasks}
    existing = {
        r.rule_id: r
        for r in db.query(ScreenTimeReward).filter(
            ScreenTimeReward.child_id == child_id, ScreenTimeReward.reward_date == today
        )
    }
    now = datetime.now(UTC)
    changed = False
    for rule in rules:
        reward = existing.get(rule.id)
        if rule.task_list_id in done:
            # Keep the copied label current, so a renamed list reads right in Admin.
            if label_by_list.get(rule.task_list_id) and rule.task_list_label != label_by_list[rule.task_list_id]:
                rule.task_list_label = label_by_list[rule.task_list_id]
                changed = True
            if reward is None:
                db.add(ScreenTimeReward(
                    rule_id=rule.id, child_id=child_id, reward_date=today, provider=rule.provider,
                    task_list_id=rule.task_list_id, task_list_label=rule.task_list_label,
                    device=rule.device, app=rule.app,
                    family_link_device_id=rule.family_link_device_id,
                    family_link_app_package=rule.family_link_app_package,
                    minutes=rule.minutes,
                ))
                changed = True
            elif reward.revoked_at is not None and reward.claimed_at is None:
                reward.revoked_at = None
                changed = True
        elif reward is not None and reward.claimed_at is None and reward.revoked_at is None:
            reward.revoked_at = now
            changed = True

    if not changed:
        return
    try:
        db.commit()
    except IntegrityError:
        # Two polls earned the same reward at the same moment — the other one won,
        # which is exactly the outcome wanted.
        db.rollback()


def sync_rewards_best_effort(db: Session, *args) -> None:
    """`sync_rewards`, never failing the caller: a task completion or a poll of today's
    tasks must work even if this goes wrong. The next poll tries again."""
    try:
        sync_rewards(db, *args)
    except Exception:
        db.rollback()
        logger.exception("Failed to update screen-time rewards")


# ─── Kiosk: list and claim ────────────────────────────────────────────────────


def list_todays_rewards(db: Session, child_id: str) -> list[ScreenTimeReward]:
    """Today's rewards for one child that still count — what the kiosk shows. A withdrawn
    reward is simply hidden: unlike a revoked coin bonus, the child never had it."""
    from app.services.tasks import _today_local

    return (
        db.query(ScreenTimeReward)
        .filter(
            ScreenTimeReward.child_id == child_id,
            ScreenTimeReward.reward_date == _today_local(),
            ScreenTimeReward.revoked_at.is_(None),
        )
        .order_by(ScreenTimeReward.id)
        .all()
    )


def claim_reward(db: Session, child_id: str, reward_id: int) -> ScreenTimeReward:
    """The child taps the reward on the kiosk. Only today's, pending reward can be claimed."""
    from app.services.tasks import _today_local

    reward = db.get(ScreenTimeReward, reward_id)
    if reward is None:
        raise ScreenTimeRewardNotFoundError(reward_id)
    if reward.child_id != child_id:
        raise ScreenTimeRewardNotOwnedError(reward_id)

    # Atomic: two taps at once can't both claim it (same idea as ADR-0005).
    claimed = (
        db.query(ScreenTimeReward)
        .filter(
            ScreenTimeReward.id == reward_id,
            ScreenTimeReward.reward_date == _today_local(),
            ScreenTimeReward.claimed_at.is_(None),
            ScreenTimeReward.revoked_at.is_(None),
        )
        .update({"claimed_at": datetime.now(UTC)}, synchronize_session=False)
    )
    if claimed == 0:
        db.rollback()
        raise ScreenTimeRewardUnavailableError(reward_id)
    db.commit()
    db.refresh(reward)

    try:
        attempt_automatic_grant(db, reward)
        db.refresh(reward)
    except Exception:
        # Whatever went wrong, the claim above already committed -- the child keeps
        # the reward either way, exactly the ADR-0046 guarantee this is here for.
        logger.exception("Automatic grant attempt crashed for reward %s", reward.id)

    return reward


def attempt_automatic_grant(db: Session, reward: ScreenTimeReward) -> bool:
    """Best-effort automatic grant through the reward's provider module (ADR-0046
    step 3) — right now, only Family Link has one. Returns whether it actually
    happened. Never raises: not configured, unreachable, or a rejected grant all
    just mean "stay claimed, not granted" -- the same state step 1 already left a
    claimed reward in, so a household that never sets up the module sees no
    difference at all.
    """
    provider = INCENTIVE_PROVIDERS.get(reward.provider)
    if provider is None or not provider.automatic:
        return False
    url = settings.familylink_provider_url
    if not url:
        return False

    try:
        response = httpx.post(
            f"{url.rstrip('/')}/grant",
            json={
                "reward_id": str(reward.id),
                "child": reward.child_id,
                "device": reward.device,
                "app": reward.app,
                "minutes": reward.minutes,
                "device_id": reward.family_link_device_id,
                "app_package": reward.family_link_app_package,
            },
            timeout=FAMILYLINK_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Automatic grant failed for reward %s: %s", reward.id, exc)
        return False

    try:
        grant_reward(db, reward.id)
    except (ScreenTimeRewardNotFoundError, ScreenTimeRewardUnavailableError):
        # The module did its part; this would only happen from a concurrent
        # manual grant landing in the same instant. Nothing to recover: the
        # reward is granted either way, just not by this call.
        return False
    logger.info("Reward %s granted automatically via %s", reward.id, reward.provider)
    return True


# ─── Admin: history and grant ─────────────────────────────────────────────────


def list_recent_rewards(db: Session) -> list[ScreenTimeReward]:
    """Every reward of the last `ADMIN_HISTORY_DAYS` days, newest first — plus any claimed
    reward still waiting to be granted, however old, so none is ever forgotten."""
    from app.services.tasks import _today_local

    since = _today_local() - timedelta(days=ADMIN_HISTORY_DAYS)
    return (
        db.query(ScreenTimeReward)
        .filter(
            (ScreenTimeReward.reward_date >= since)
            | (ScreenTimeReward.claimed_at.is_not(None) & ScreenTimeReward.granted_at.is_(None))
        )
        .order_by(ScreenTimeReward.reward_date.desc(), ScreenTimeReward.id.desc())
        .all()
    )


def grant_reward(db: Session, reward_id: int) -> ScreenTimeReward:
    """The parent has given the time in Family Link and ticks the reward as granted."""
    reward = db.get(ScreenTimeReward, reward_id)
    if reward is None:
        raise ScreenTimeRewardNotFoundError(reward_id)
    granted = (
        db.query(ScreenTimeReward)
        .filter(
            ScreenTimeReward.id == reward_id,
            ScreenTimeReward.claimed_at.is_not(None),
            ScreenTimeReward.granted_at.is_(None),
        )
        .update({"granted_at": datetime.now(UTC)}, synchronize_session=False)
    )
    if granted == 0:
        db.rollback()
        raise ScreenTimeRewardUnavailableError(reward_id)
    db.commit()
    db.refresh(reward)
    return reward


def reward_status(reward: ScreenTimeReward) -> str:
    if reward.granted_at is not None:
        return "granted"
    if reward.claimed_at is not None:
        return "claimed"
    if reward.revoked_at is not None:
        return "revoked"
    return "pending"
