"""Screen-time rewards (ADR-0046, step 1): rules in Admin, claim on the kiosk, grant by hand."""
from datetime import UTC, datetime
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.error_codes import coded
from app.db.session import get_db
from app.models import ScreenTimeReward, ScreenTimeRule
from app.schemas import (
    CreateScreenTimeRuleRequest,
    IncentiveProviderOut,
    ProviderManagedRequest,
    ScreenTimeAppChoice,
    ScreenTimeExtraTarget,
    ScreenTimeRewardOut,
    ScreenTimeRuleOut,
    ScreenTimeTaskListRef,
    TaskGroupOut,
    UpdateScreenTimeRuleRequest,
)
from app.services import screen_time
from app.services.history import TOTAL_HEADER, HistoryEntryInUseError
from app.services.task_provider import TaskGroup, get_task_provider
from app.services.tasks import UnknownChildError, _child_config


class ClaimScreenTimeRewardRequest(BaseModel):
    """Which of the reward's own `app_choices`/`offer_whole_device` the child picked --
    both optional, and ignored when the reward never had a choice to make."""

    app_package: str | None = None
    whole_device: bool = False


router = APIRouter(tags=["screen-time"])


def _app_choices_out(raw: str | None) -> list[ScreenTimeAppChoice]:
    return [ScreenTimeAppChoice(package=c.package, label=c.label) for c in screen_time.decode_app_choices(raw)]


def _rule_out(r: ScreenTimeRule) -> ScreenTimeRuleOut:
    return ScreenTimeRuleOut(
        id=r.id, child_id=r.child_id, provider=r.provider,
        task_list_id=r.task_list_id, task_list_label=r.task_list_label,
        task_lists=[ScreenTimeTaskListRef(id=tl.id, label=tl.label) for tl in screen_time.rule_task_lists(r)],
        device=r.device, app=r.app, device_id=r.family_link_device_id,
        app_choices=_app_choices_out(r.family_link_app_choices),
        offer_whole_device=r.family_link_offer_whole_device,
        minutes=r.minutes, active=r.active, bundle_id=r.bundle_id,
    )


def _iso(value: datetime | None) -> str | None:
    # Stored naive but always UTC (same convention as TaskOccurrence.completed_at).
    return value.replace(tzinfo=UTC).isoformat() if value is not None else None


def _reward_out(r: ScreenTimeReward) -> ScreenTimeRewardOut:
    return ScreenTimeRewardOut(
        id=r.id, rule_id=r.rule_id, child_id=r.child_id, reward_date=r.reward_date.isoformat(),
        provider=r.provider,
        task_list_id=r.task_list_id, task_list_label=r.task_list_label,
        task_lists=[ScreenTimeTaskListRef(id=tl.id, label=tl.label) for tl in screen_time.reward_task_lists(r)],
        device=r.device, app=r.app,
        app_choices=_app_choices_out(r.family_link_app_choices),
        offer_whole_device=r.family_link_offer_whole_device,
        minutes=r.minutes, status=screen_time.reward_status(r), held_reason=r.held_reason, bundle_id=r.bundle_id,
        claimed_at=_iso(r.claimed_at), granted_at=_iso(r.granted_at),
    )


def _groups_for(child_id: str) -> list[TaskGroup]:
    try:
        child = _child_config(child_id)
    except UnknownChildError:
        raise HTTPException(status_code=404, detail="Unknown child")
    try:
        return get_task_provider(child).list_groups(child)
    except Exception:  # noqa: BLE001 - any provider failure means the lists can't be read
        raise HTTPException(status_code=502, detail="Could not read the task lists", headers=coded("lists_unreadable"))


@router.get("/screen-time/providers", response_model=list[IncentiveProviderOut])
def list_providers(db: Session = Depends(get_db)) -> list[IncentiveProviderOut]:  # noqa: B008 - FastAPI DI idiom
    away = screen_time.handed_back(db)
    return [
        IncentiveProviderOut(
            id=p.id, label=p.label, target_label=p.target_label, item_label=p.item_label,
            automatic=p.automatic, catalog=p.catalog, managed=p.id not in away,
            configured=bool(getattr(settings, p.url_setting)),
        )
        for p in screen_time.INCENTIVE_PROVIDERS.values()
    ]


@router.put("/screen-time/providers/{provider_id}/managed", response_model=list[IncentiveProviderOut])
def set_provider_managed(
    provider_id: str, body: ProviderManagedRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> list[IncentiveProviderOut]:
    """Who decides the limits: Kids-TaDa, or only the system's own app (ADR-0070)."""
    try:
        screen_time.set_managed(db, provider_id, body.managed)
    except screen_time.UnknownProviderError:
        raise HTTPException(status_code=404, detail="Unknown provider")
    return list_providers(db)


@router.get("/children/{child_id}/task-groups", response_model=list[TaskGroupOut])
def list_task_groups(child_id: str) -> list[TaskGroupOut]:
    return [TaskGroupOut(id=g.id, label=g.label, title=g.title) for g in _groups_for(child_id)]


@router.get("/children/{child_id}/screen-time/familylink-catalog")
def familylink_catalog(child_id: str) -> dict:
    """This child's real devices/apps, straight from Family Link, for Admin's rule-form
    dropdown (ADR-0046 follow-up). 404 when the module isn't configured at all, 502 when
    it is but can't be reached right now -- either way the frontend falls back to the
    original free-text inputs, so this never blocks creating a rule."""
    url = settings.familylink_provider_url
    if not url:
        raise HTTPException(status_code=404, detail="Family Link module is not configured")
    try:
        response = httpx.get(
            f"{url.rstrip('/')}/people/{child_id}/catalog", timeout=screen_time.FAMILYLINK_TIMEOUT_SECONDS
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not reach the Family Link module") from exc
    return response.json()


@router.get("/screen-time/rules", response_model=list[ScreenTimeRuleOut])
def admin_list_rules(db: Session = Depends(get_db)) -> list[ScreenTimeRuleOut]:  # noqa: B008 - FastAPI DI idiom
    return [_rule_out(r) for r in screen_time.list_rules(db)]


@router.post("/children/{child_id}/screen-time/rules", response_model=ScreenTimeRuleOut)
def admin_create_rule(
    child_id: str, body: CreateScreenTimeRuleRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> ScreenTimeRuleOut:
    groups = _groups_for(child_id)
    choices = [screen_time.AppChoice(c.package, c.label) for c in body.app_choices]
    try:
        rule = screen_time.create_rule(
            db, child_id, groups, body.task_list_ids, body.device, body.app, body.minutes, body.provider,
            body.device_id, None, choices, body.offer_whole_device,
            [_extra_target(t) for t in body.also],
        )
    except screen_time.UnknownProviderError:
        raise HTTPException(status_code=400, detail="Unknown provider")
    except screen_time.DuplicateProviderError:
        raise HTTPException(status_code=400, detail="Each provider can be used once per reward")
    except screen_time.UnknownTaskListError:
        raise HTTPException(status_code=400, detail="This list is not one of this child's lists")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _rule_out(rule)


def _extra_target(t: ScreenTimeExtraTarget) -> screen_time.ExtraTarget:
    return screen_time.ExtraTarget(t.provider, t.device, t.app, t.minutes)


@router.post("/screen-time/rules/{rule_id}/also", response_model=ScreenTimeRuleOut)
def admin_extend_rule(
    rule_id: int, body: ScreenTimeExtraTarget, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> ScreenTimeRuleOut:
    """The same finished lists give time in one more place (ADR-0066)."""
    try:
        rule = screen_time.extend_rule(db, rule_id, _extra_target(body))
    except screen_time.RuleNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown rule")
    except screen_time.UnknownProviderError:
        raise HTTPException(status_code=400, detail="Unknown provider")
    except screen_time.DuplicateProviderError:
        raise HTTPException(status_code=409, detail="This reward already gives time there", headers=coded("already_there"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _rule_out(rule)


@router.put("/screen-time/rules/{rule_id}", response_model=ScreenTimeRuleOut)
def admin_update_rule(
    rule_id: int, body: UpdateScreenTimeRuleRequest, db: Session = Depends(get_db)  # noqa: B008 - FastAPI DI idiom
) -> ScreenTimeRuleOut:
    choices = [screen_time.AppChoice(c.package, c.label) for c in body.app_choices]
    try:
        rule = screen_time.update_rule(
            db, rule_id, body.device, body.app, body.minutes, body.active,
            body.device_id, None, choices, body.offer_whole_device,
        )
    except screen_time.RuleNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown rule")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _rule_out(rule)


@router.delete("/screen-time/rules/{rule_id}", status_code=204)
def admin_delete_rule(rule_id: int, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    try:
        screen_time.delete_rule(db, rule_id)
    except screen_time.RuleNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown rule")


@router.get("/screen-time/rewards", response_model=list[ScreenTimeRewardOut])
def admin_list_rewards(
    response: Response,
    scope: Literal["history"] | None = None,
    limit: int | None = Query(default=None, ge=1, le=500),
    before_id: int | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> list[ScreenTimeRewardOut]:
    """The last two weeks and whatever still waits for a parent. `scope=history`: only what is
    over and from before today, paged with `limit` / `before_id` (ADR-0053)."""
    if scope == "history":
        response.headers[TOTAL_HEADER] = str(screen_time.count_reward_history(db))
        return [_reward_out(r) for r in screen_time.list_reward_history(db, limit, before_id)]
    return [_reward_out(r) for r in screen_time.list_recent_rewards(db)]


@router.delete("/screen-time/rewards/history")
def admin_delete_reward_history(db: Session = Depends(get_db)) -> dict[str, int]:  # noqa: B008 - FastAPI DI idiom
    """Empties Admin's history: everything the folded list shows (ADR-0067)."""
    return {"deleted": screen_time.delete_reward_history(db)}


@router.delete("/screen-time/rewards/{entry_id}", status_code=204)
def admin_delete_reward(entry_id: int, db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
    """One entry off Admin's history; coins and Stats don't change (ADR-0067)."""
    try:
        screen_time.delete_reward_from_history(db, entry_id)
    except screen_time.ScreenTimeRewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown entry")
    except HistoryEntryInUseError:
        raise HTTPException(status_code=409, detail="Still running or waiting")


@router.post("/screen-time/rewards/{reward_id}/grant", response_model=ScreenTimeRewardOut)
def admin_grant_reward(reward_id: int, db: Session = Depends(get_db)) -> ScreenTimeRewardOut:  # noqa: B008 - FastAPI DI idiom
    try:
        reward = screen_time.grant_reward(db, reward_id)
    except screen_time.ScreenTimeRewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")
    except screen_time.ScreenTimeRewardUnavailableError:
        raise HTTPException(status_code=409, detail="Not claimed yet, or already granted")
    return _reward_out(reward)


@router.post("/screen-time/rewards/{reward_id}/override", response_model=ScreenTimeRewardOut)
def admin_override_reward(reward_id: int, db: Session = Depends(get_db)) -> ScreenTimeRewardOut:  # noqa: B008 - FastAPI DI idiom
    """A parent grants a held reward anyway (Steam: opens today's hours too, until midnight)."""
    try:
        reward = screen_time.override_reward(db, reward_id)
    except screen_time.ScreenTimeRewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")
    except screen_time.ScreenTimeRewardUnavailableError:
        raise HTTPException(status_code=409, detail="This reward isn't waiting for a decision")
    except screen_time.ScreenTimeProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc), headers=coded(exc.code) if exc.code else None)
    return _reward_out(reward)


@router.post("/screen-time/rewards/{reward_id}/decline", response_model=ScreenTimeRewardOut)
def admin_decline_reward(reward_id: int, db: Session = Depends(get_db)) -> ScreenTimeRewardOut:  # noqa: B008 - FastAPI DI idiom
    """A parent decides not to grant a claimed or held reward; the kiosk shows it."""
    try:
        reward = screen_time.decline_reward(db, reward_id)
    except screen_time.ScreenTimeRewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")
    except screen_time.ScreenTimeRewardUnavailableError:
        raise HTTPException(status_code=409, detail="Not claimed, or already decided")
    return _reward_out(reward)


@router.get("/children/{child_id}/screen-time/rewards", response_model=list[ScreenTimeRewardOut])
def list_child_rewards(child_id: str, db: Session = Depends(get_db)) -> list[ScreenTimeRewardOut]:  # noqa: B008 - FastAPI DI idiom
    return [_reward_out(r) for r in screen_time.list_todays_rewards(db, child_id)]


@router.post(
    "/children/{child_id}/screen-time/rewards/{reward_id}/claim", response_model=ScreenTimeRewardOut
)
def claim_reward(
    child_id: str, reward_id: int,
    body: ClaimScreenTimeRewardRequest | None = None,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> ScreenTimeRewardOut:
    body = body or ClaimScreenTimeRewardRequest()
    try:
        reward = screen_time.claim_reward(db, child_id, reward_id, body.app_package, body.whole_device)
    except screen_time.ScreenTimeRewardNotFoundError:
        raise HTTPException(status_code=404, detail="Unknown reward")
    except screen_time.ScreenTimeRewardNotOwnedError:
        raise HTTPException(status_code=403, detail="This reward is not this child's")
    except screen_time.ScreenTimeRewardUnavailableError:
        raise HTTPException(status_code=409, detail="Already claimed, withdrawn, or from another day")
    except screen_time.InvalidScreenTimeChoiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return _reward_out(reward)
