"""Screen-time rewards (ADR-0046) — earned by finishing a whole Google Tasks list.

A parent sets a rule: "when every task of this child's list *X* is done today, the child
earns *N* minutes on device *D* (optionally on app *A*)". The list is the same group the
kiosk draws as one section: it is shown on the weekdays its DAYCODE title says
(ADR-0019), and its tasks carry their own times (ADR-0009). "Every task done today" uses
exactly the same rule as the kiosk's `sectionAllDone`: the list has at least one task
today, and each of them has a local completion for today (ADR-0003).

Each rule names the **provider** the time is granted in — Google Family Link or Steam
(ADR-0048) (`INCENTIVE_PROVIDERS` below). Claiming a reward always lands it in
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

import json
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
# Longer than homework's provider calls (8s): a grant means several sequential real
# upstream calls inside the provider module (Family Link: read the app's limit, then
# write it; Steam: read, write, read back), each of which can take a few seconds.
# Still bounded, because the child is waiting on the kiosk for this to finish either way.
FAMILYLINK_TIMEOUT_SECONDS = 15.0
PROVIDER_TIMEOUT_SECONDS = FAMILYLINK_TIMEOUT_SECONDS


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
    # "this provider has a module at all".
    automatic: bool = False
    # The Settings field holding this provider's module URL; empty there = the
    # automatic attempt is off, same two-switch pattern for every provider.
    url_setting: str | None = None
    # Whether Admin can fetch a live catalog of real devices/apps for the rule
    # form (only Family Link: a Steam reward is account-wide, nothing to pick).
    catalog: bool = False


# Adding a provider here is all it takes for Admin to offer it.
INCENTIVE_PROVIDERS: dict[str, IncentiveProvider] = {
    p.id: p
    for p in (
        IncentiveProvider(
            id="family_link", label="Google Family Link",
            target_label="Appareil", item_label="Application",
            automatic=True, url_setting="familylink_provider_url", catalog=True,
        ),
        # Steam Families limits playtime per account, never per game (ADR-0048): the
        # "Jeu" a rule names is a label on the kiosk card, the minutes go to the account.
        IncentiveProvider(
            id="steam", label="Steam",
            target_label="Compte", item_label="Jeu",
            automatic=True, url_setting="steam_provider_url",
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


class ScreenTimeProviderError(Exception):
    """A parent's override could not be granted by the provider's module."""


class InvalidScreenTimeChoiceError(Exception):
    """The claim named an app (or "whole device") that isn't one of the reward's own
    configured options."""


# ─── App choices (ADR-0046 follow-up: the child picks at claim time) ──────────


@dataclass(frozen=True)
class AppChoice:
    package: str
    label: str


def encode_app_choices(choices: list[AppChoice]) -> str | None:
    if not choices:
        return None
    return json.dumps([{"package": c.package, "label": c.label} for c in choices])


def decode_app_choices(raw: str | None) -> list[AppChoice]:
    if not raw:
        return []
    return [AppChoice(package=c["package"], label=c["label"]) for c in json.loads(raw)]


def _rule_app_choices(rule: ScreenTimeRule) -> list[AppChoice]:
    """The menu configured on this rule. A rule created with the single-app dropdown
    (before this existed) has no `family_link_app_choices` but still has
    `family_link_app_package` -- treated here as a one-item menu, so nothing needs to be
    migrated for a rule a household already created."""
    choices = decode_app_choices(rule.family_link_app_choices)
    if choices:
        return choices
    if rule.family_link_app_package:
        return [AppChoice(rule.family_link_app_package, rule.app or rule.family_link_app_package)]
    return []


# ─── Task lists (ADR-0046 follow-up: a rule can require several) ──────────────


@dataclass(frozen=True)
class TaskListRef:
    id: str
    label: str


def encode_task_lists(lists: list[TaskListRef]) -> str | None:
    if not lists:
        return None
    return json.dumps([{"id": tl.id, "label": tl.label} for tl in lists])


def decode_task_lists(raw: str | None) -> list[TaskListRef]:
    if not raw:
        return []
    return [TaskListRef(id=tl["id"], label=tl["label"]) for tl in json.loads(raw)]


def rule_task_lists(rule: ScreenTimeRule) -> list[TaskListRef]:
    """Always at least one -- the primary list plus any extras. A rule from before this
    existed has no extras, so this is just `[primary]`, exactly today's behaviour."""
    return [TaskListRef(rule.task_list_id, rule.task_list_label)] + decode_task_lists(rule.extra_task_lists)


def reward_task_lists(reward: ScreenTimeReward) -> list[TaskListRef]:
    return [TaskListRef(reward.task_list_id, reward.task_list_label)] + decode_task_lists(reward.extra_task_lists)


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
    db: Session, child_id: str, groups: list[TaskGroup], task_list_ids: list[str],
    device: str, app: str | None, minutes: int, provider: str = DEFAULT_PROVIDER,
    family_link_device_id: str | None = None, family_link_app_package: str | None = None,
    app_choices: list[AppChoice] | None = None, offer_whole_device: bool = False,
) -> ScreenTimeRule:
    """`groups` is the child's own lists, as the task provider sees them right now — every
    id in `task_list_ids` must be one of them, so a rule can never point at another child's
    list (ADR-0008). Labels are copied from there, not trusted from the request. The reward
    is earned only once every task of every targeted list is done today (ADR-0046
    follow-up) -- a single list is the common case and behaves exactly as before.

    `family_link_device_id` is the real device id, when picked from the live catalog
    dropdown instead of typing a label -- optional, otherwise unused (free-text `device`
    stays as-is either way). `app_choices`/`offer_whole_device` are the menu the child
    picks from at claim time (ADR-0046 follow-up); `family_link_app_package` is kept only
    for an old caller that still passes a single pre-chosen app -- new rules should use
    `app_choices` instead, even for a single app."""
    if provider not in INCENTIVE_PROVIDERS:
        raise UnknownProviderError(provider)
    if not task_list_ids:
        raise ValueError("At least one task list is required")
    by_id = {g.id: g for g in groups}
    matched: list[TaskGroup] = []
    for task_list_id in task_list_ids:
        group = by_id.get(task_list_id)
        if group is None:
            raise UnknownTaskListError(task_list_id)
        matched.append(group)
    _check_minutes(minutes)
    rule = ScreenTimeRule(
        child_id=child_id, provider=provider,
        task_list_id=matched[0].id, task_list_label=matched[0].label,
        extra_task_lists=encode_task_lists([TaskListRef(g.id, g.label) for g in matched[1:]]),
        device=_clean_text(device, "device", required=True),
        app=_clean_text(app, "app", required=False),
        family_link_device_id=family_link_device_id or None,
        family_link_app_package=family_link_app_package or None,
        family_link_app_choices=encode_app_choices(app_choices or []),
        family_link_offer_whole_device=offer_whole_device,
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
    app_choices: list[AppChoice] | None = None, offer_whole_device: bool = False,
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
    rule.family_link_app_choices = encode_app_choices(app_choices or [])
    rule.family_link_offer_whole_device = offer_whole_device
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

    * A rule earns its reward for today once every task of every one of its targeted lists
      is done today (created, or brought back if it had been withdrawn and was never
      claimed) -- a single list is the common case. A targeted list with no tasks at all
      today is simply skipped, as long as at least one targeted list does have tasks today
      (a rule whose every targeted list is inactive today never earns).
    * A rule that is no longer earned has its unclaimed reward withdrawn.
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
    today_list_ids = {t.section_id for t in provider_tasks}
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
        task_lists = rule_task_lists(rule)
        relevant_ids = [tl.id for tl in task_lists if tl.id in today_list_ids]
        earned = bool(relevant_ids) and all(tid in done for tid in relevant_ids)
        if earned:
            # Keep copied labels current, so a renamed list reads right in Admin.
            refreshed = [TaskListRef(tl.id, label_by_list.get(tl.id, tl.label)) for tl in task_lists]
            if refreshed != task_lists:
                rule.task_list_label = refreshed[0].label
                rule.extra_task_lists = encode_task_lists(refreshed[1:])
                task_lists = refreshed
                changed = True
            if reward is None:
                choices = _rule_app_choices(rule)
                offer_whole = rule.family_link_offer_whole_device
                effective_count = len(choices) + (1 if offer_whole else 0)
                if effective_count >= 2:
                    # Nothing to choose yet -- the child picks at claim time.
                    resolved_app, resolved_package = None, None
                elif effective_count == 1 and choices:
                    resolved_app, resolved_package = choices[0].label, choices[0].package
                else:
                    # 0 effective options: today's path, unchanged (free-text app, or
                    # plain device-wide reward).
                    resolved_app, resolved_package = rule.app, rule.family_link_app_package
                db.add(ScreenTimeReward(
                    rule_id=rule.id, child_id=child_id, reward_date=today, provider=rule.provider,
                    task_list_id=task_lists[0].id, task_list_label=task_lists[0].label,
                    extra_task_lists=encode_task_lists(task_lists[1:]),
                    device=rule.device, app=resolved_app,
                    family_link_device_id=rule.family_link_device_id,
                    family_link_app_package=resolved_package,
                    family_link_app_choices=encode_app_choices(choices) if effective_count >= 2 else None,
                    family_link_offer_whole_device=offer_whole if effective_count >= 2 else False,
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


def _resolve_claim_choice(
    reward: ScreenTimeReward, chosen_app_package: str | None, chosen_whole_device: bool,
) -> tuple[str | None, str | None]:
    """What `app`/`family_link_app_package` should end up as once this reward is claimed.

    A reward with fewer than 2 effective options already has its final values from
    `sync_rewards` -- anything the caller sent is ignored, there's nothing to choose.
    Otherwise the caller must name one of the reward's own configured options."""
    choices = decode_app_choices(reward.family_link_app_choices)
    effective_count = len(choices) + (1 if reward.family_link_offer_whole_device else 0)
    if effective_count < 2:
        return reward.app, reward.family_link_app_package
    if chosen_whole_device:
        if not reward.family_link_offer_whole_device:
            raise InvalidScreenTimeChoiceError("Whole device was not offered for this reward")
        return None, None
    match = next((c for c in choices if c.package == chosen_app_package), None)
    if match is None:
        raise InvalidScreenTimeChoiceError(f"{chosen_app_package!r} is not one of this reward's choices")
    return match.label, match.package


def claim_reward(
    db: Session, child_id: str, reward_id: int,
    chosen_app_package: str | None = None, chosen_whole_device: bool = False,
) -> ScreenTimeReward:
    """The child taps the reward on the kiosk. Only today's, pending reward can be claimed.

    `chosen_app_package`/`chosen_whole_device` name which of the reward's own configured
    options the child picked, when there was more than one (ADR-0046 follow-up) --
    validated against the reward's own `family_link_app_choices`/`family_link_offer_whole_device`
    *before* anything is marked claimed, so a bad request claims nothing."""
    from app.services.tasks import _today_local

    reward = db.get(ScreenTimeReward, reward_id)
    if reward is None:
        raise ScreenTimeRewardNotFoundError(reward_id)
    if reward.child_id != child_id:
        raise ScreenTimeRewardNotOwnedError(reward_id)

    resolved_app, resolved_package = _resolve_claim_choice(reward, chosen_app_package, chosen_whole_device)

    # Atomic: two taps at once can't both claim it (same idea as ADR-0005).
    claimed = (
        db.query(ScreenTimeReward)
        .filter(
            ScreenTimeReward.id == reward_id,
            ScreenTimeReward.reward_date == _today_local(),
            ScreenTimeReward.claimed_at.is_(None),
            ScreenTimeReward.revoked_at.is_(None),
        )
        .update(
            {"claimed_at": datetime.now(UTC), "app": resolved_app, "family_link_app_package": resolved_package},
            synchronize_session=False,
        )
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


# The provider module's way of saying "don't grant this on your own, ask a parent"
# (Steam: today has no allowed hours, so extra minutes couldn't be used -- ADR-0048).
HOLD_CODES = {"not_playable_today"}


def _hold_code(response: httpx.Response) -> str | None:
    if response.status_code != 409:
        return None
    try:
        detail = response.json().get("detail")
    except ValueError:
        return None
    code = detail.get("code") if isinstance(detail, dict) else None
    return code if code in HOLD_CODES else None


def _call_grant(reward: ScreenTimeReward, url: str, allow_outside_hours: bool = False) -> httpx.Response:
    return httpx.post(
        f"{url.rstrip('/')}/grant",
        json={
            "reward_id": str(reward.id),
            "child": reward.child_id,
            "device": reward.device,
            "app": reward.app,
            "minutes": reward.minutes,
            "device_id": reward.family_link_device_id,
            "app_package": reward.family_link_app_package,
            "allow_outside_hours": allow_outside_hours,
        },
        timeout=PROVIDER_TIMEOUT_SECONDS,
    )


def attempt_automatic_grant(db: Session, reward: ScreenTimeReward) -> bool:
    """Best-effort automatic grant through the reward's provider module (ADR-0046
    step 3; Steam: ADR-0048). Returns whether it actually
    happened. Never raises: not configured, unreachable, or a rejected grant all
    just mean "stay claimed, not granted" -- the same state step 1 already left a
    claimed reward in, so a household that never sets up the module sees no
    difference at all.
    """
    provider = INCENTIVE_PROVIDERS.get(reward.provider)
    if provider is None or not provider.automatic or not provider.url_setting:
        return False
    url = getattr(settings, provider.url_setting, "")
    if not url:
        return False

    try:
        response = _call_grant(reward, url)
        hold = _hold_code(response)
        if hold:
            # Not a failure: the module wants a parent to decide. The reward stays claimed,
            # marked on hold, so Admin and the kiosk can say so.
            reward.held_reason = hold
            db.commit()
            logger.info("Reward %s held for a parent's decision: %s", reward.id, hold)
            return False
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
            | (
                ScreenTimeReward.claimed_at.is_not(None)
                & ScreenTimeReward.granted_at.is_(None)
                & ScreenTimeReward.declined_at.is_(None)
            )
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
            ScreenTimeReward.declined_at.is_(None),
        )
        .update({"granted_at": datetime.now(UTC)}, synchronize_session=False)
    )
    if granted == 0:
        db.rollback()
        raise ScreenTimeRewardUnavailableError(reward_id)
    db.commit()
    db.refresh(reward)
    return reward


def override_reward(db: Session, reward_id: int) -> ScreenTimeReward:
    """A parent grants a held reward anyway (Steam: opens today's hours too, in the one-day
    override only). Fails loudly -- the parent is right there to see why."""
    reward = db.get(ScreenTimeReward, reward_id)
    if reward is None:
        raise ScreenTimeRewardNotFoundError(reward_id)
    if reward_status(reward) != "on_hold":
        raise ScreenTimeRewardUnavailableError(reward_id)
    provider = INCENTIVE_PROVIDERS.get(reward.provider)
    url = getattr(settings, provider.url_setting, "") if provider and provider.url_setting else ""
    if not url:
        raise ScreenTimeProviderError("Le module du fournisseur n'est pas configuré.")
    try:
        response = _call_grant(reward, url, allow_outside_hours=True)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise ScreenTimeProviderError(f"Le module n'a pas pu l'accorder : {exc}") from exc
    return grant_reward(db, reward_id)


def decline_reward(db: Session, reward_id: int) -> ScreenTimeReward:
    """A parent decides not to grant a claimed reward. Final; the kiosk says so."""
    reward = db.get(ScreenTimeReward, reward_id)
    if reward is None:
        raise ScreenTimeRewardNotFoundError(reward_id)
    if reward_status(reward) not in ("claimed", "on_hold"):
        raise ScreenTimeRewardUnavailableError(reward_id)
    reward.declined_at = datetime.now(UTC)
    db.commit()
    db.refresh(reward)
    return reward


def reward_status(reward: ScreenTimeReward) -> str:
    if reward.granted_at is not None:
        return "granted"
    if reward.declined_at is not None:
        return "declined"
    if reward.claimed_at is not None:
        return "on_hold" if reward.held_reason else "claimed"
    if reward.revoked_at is not None:
        return "revoked"
    return "pending"
