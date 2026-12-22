"""
Unit tests for screen-time rewards (app/services/screen_time.py, ADR-0046 step 1).

Business rules under test:
  - A "group" is one Google Tasks list (one kiosk section). Its reward is earned once
    every one of today's tasks in that list is done today — not before, and never
    for another list.
  - At most one reward per rule per day, however many polls or taps happen.
  - An undo (or a new task) withdraws an unclaimed reward; finishing the list again
    the same day brings it back. A claimed reward is never withdrawn.
  - Only the owning child can claim, only once, and only today's reward.
  - A parent can only grant a claimed reward, once.
  - A rule can only target one of the child's own lists.

To run just this file:
    pytest tests/unit/test_screen_time.py -v
"""
from datetime import timedelta
from typing import ClassVar

import httpx
import pytest

from app.core.config import ChildConfig, settings
from app.services import task_provider
from app.services.task_provider import ProviderTask, TaskGroup
from tests.unit.test_tasks import FakeTaskProvider, _today


def _grant_response(status: int, body: dict | None = None) -> httpx.Response:
    return httpx.Response(
        status, json=body or {}, request=httpx.Request("POST", "http://kids-tada-familylink:8004/grant")
    )


class FakeProviderWithGroups(FakeTaskProvider):
    """Adds `list_groups`: every section any task was added to, plus explicit extras."""

    def __init__(self) -> None:
        super().__init__()
        self.extra_groups: dict[str, list[TaskGroup]] = {}

    def list_groups(self, child: ChildConfig) -> list[TaskGroup]:
        seen: dict[str, TaskGroup] = {}
        for t in self.tasks_by_child.get(child.id, []):
            seen.setdefault(t.section_id, TaskGroup(id=t.section_id, label=t.section_label, title=t.section_label))
        for g in self.extra_groups.get(child.id, []):
            seen.setdefault(g.id, g)
        return list(seen.values())


@pytest.fixture
def provider(monkeypatch) -> FakeProviderWithGroups:
    fake = FakeProviderWithGroups()
    monkeypatch.setattr(task_provider, "_provider", fake)
    return fake


@pytest.fixture
def children(monkeypatch) -> None:
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Child 1", "p", "#fff", "c.json", "t.json"),
        ChildConfig("child2", "Child 2", "p", "#000", "c.json", "t.json"),
    ])


def _occ(task_id: str) -> str:
    return f"{task_id}_{_today()}"


def _rule(db, provider, child_id="child1", list_id="soir", list_ids=None, minutes=20, app="Minecraft"):
    from app.services.screen_time import create_rule

    return create_rule(
        db, child_id, provider.list_groups(next(c for c in settings.children if c.id == child_id)),
        list_ids or [list_id], "Tablette", app, minutes,
    )


def _setup_evening_list(provider) -> None:
    provider.add_task("child1", "devoirs", "Devoirs", section="soir")
    provider.add_task("child1", "dents", "Dents", section="soir")
    provider.add_task("child1", "lit", "Faire son lit", section="matin")


def _rewards(db, child_id="child1"):
    from app.services.screen_time import list_todays_rewards

    return list_todays_rewards(db, child_id)


class TestEarning:
    def test_finishing_every_task_of_the_list_earns_the_reward(self, db, provider, children):
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        _rule(db, provider)

        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        assert _rewards(db) == []  # one task of the list still to do

        complete_task(db, "child1", _occ("dents"), coin_value=1)
        [reward] = _rewards(db)
        assert (reward.minutes, reward.device, reward.app, reward.task_list_id) == (20, "Tablette", "Minecraft", "soir")
        assert reward.reward_date == _today()

    def test_another_list_being_finished_does_not_count(self, db, provider, children):
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        _rule(db, provider)

        complete_task(db, "child1", _occ("lit"), coin_value=1)

        assert _rewards(db) == []

    def test_a_list_with_no_tasks_today_is_never_finished(self, db, provider, children):
        """A list whose DAYCODE excludes today has no tasks today, so it can't be earned."""
        from app.services.tasks import get_todays_tasks

        _setup_evening_list(provider)
        provider.extra_groups["child1"] = [TaskGroup(id="mercredi", label="Mercredi", title="---M--- - Child 1 - Mercredi")]
        _rule(db, provider, list_id="mercredi")

        get_todays_tasks(db, "child1")

        assert _rewards(db) == []

    def test_polling_twice_earns_it_only_once(self, db, provider, children):
        from app.models import ScreenTimeReward
        from app.services.tasks import complete_task, get_todays_tasks

        _setup_evening_list(provider)
        _rule(db, provider)
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)

        get_todays_tasks(db, "child1")
        get_todays_tasks(db, "child1")

        assert db.query(ScreenTimeReward).count() == 1

    def test_a_poll_notices_a_list_finished_by_removing_its_last_pending_task(self, db, provider, children):
        from app.services.tasks import complete_task, get_todays_tasks

        _setup_evening_list(provider)
        _rule(db, provider)
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)

        provider.tasks_by_child["child1"] = [t for t in provider.tasks_by_child["child1"] if t.id != "dents"]
        get_todays_tasks(db, "child1")

        assert len(_rewards(db)) == 1

    def test_an_inactive_rule_earns_nothing(self, db, provider, children):
        from app.services.screen_time import update_rule
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        rule = _rule(db, provider)
        update_rule(db, rule.id, "Tablette", "Minecraft", 20, active=False)

        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)

        assert _rewards(db) == []

    def test_a_failure_in_the_reward_check_never_fails_the_completion(self, db, provider, children, monkeypatch):
        from app.services import screen_time
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        _rule(db, provider)

        def broken(*args, **kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(screen_time, "sync_rewards", broken)

        assert complete_task(db, "child1", _occ("devoirs"), coin_value=1)[0] == 1


class TestWithdrawing:
    def _earn(self, db, provider):
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        _rule(db, provider)
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)

    def test_an_undo_withdraws_an_unclaimed_reward_at_once(self, db, provider, children):
        from app.services.tasks import undo_task

        self._earn(db, provider)
        undo_task(db, "child1", _occ("dents"))

        assert _rewards(db) == []

    def test_finishing_the_list_again_brings_it_back(self, db, provider, children):
        from app.models import ScreenTimeReward
        from app.services.tasks import complete_task, undo_task

        self._earn(db, provider)
        undo_task(db, "child1", _occ("dents"))
        complete_task(db, "child1", _occ("dents"), coin_value=1)

        assert len(_rewards(db)) == 1
        assert db.query(ScreenTimeReward).count() == 1  # the same row, not a second one

    def test_a_new_task_in_the_list_withdraws_an_unclaimed_reward(self, db, provider, children):
        from app.services.tasks import get_todays_tasks

        self._earn(db, provider)
        provider.add_task("child1", "pyjama", "Pyjama", section="soir")
        get_todays_tasks(db, "child1")

        assert _rewards(db) == []

    def test_a_claimed_reward_is_never_withdrawn(self, db, provider, children):
        from app.services.screen_time import claim_reward
        from app.services.tasks import undo_task

        self._earn(db, provider)
        claim_reward(db, "child1", _rewards(db)[0].id)
        undo_task(db, "child1", _occ("dents"))

        [reward] = _rewards(db)
        assert reward.claimed_at is not None and reward.revoked_at is None

    def test_switching_the_rule_off_withdraws_todays_unclaimed_reward(self, db, provider, children):
        from app.services.screen_time import list_rules, update_rule

        self._earn(db, provider)
        rule = list_rules(db)[0]
        update_rule(db, rule.id, "Tablette", "Minecraft", 20, active=False)

        assert _rewards(db) == []

    def test_deleting_the_rule_keeps_a_claimed_reward_for_the_parent(self, db, provider, children):
        from app.services.screen_time import (
            claim_reward,
            delete_rule,
            list_recent_rewards,
            list_rules,
        )

        self._earn(db, provider)
        claim_reward(db, "child1", _rewards(db)[0].id)
        delete_rule(db, list_rules(db)[0].id)

        [reward] = list_recent_rewards(db)
        assert reward.claimed_at is not None and reward.minutes == 20


class TestClaimAndGrant:
    def _earned(self, db, provider):
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        _rule(db, provider)
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)
        return _rewards(db)[0]

    def test_claim_then_grant(self, db, provider, children):
        from app.services.screen_time import claim_reward, grant_reward, reward_status

        reward = self._earned(db, provider)
        assert reward_status(reward) == "pending"
        assert reward_status(claim_reward(db, "child1", reward.id)) == "claimed"
        assert reward_status(grant_reward(db, reward.id)) == "granted"

    def test_claiming_twice_is_refused(self, db, provider, children):
        from app.services.screen_time import ScreenTimeRewardUnavailableError, claim_reward

        reward = self._earned(db, provider)
        claim_reward(db, "child1", reward.id)
        with pytest.raises(ScreenTimeRewardUnavailableError):
            claim_reward(db, "child1", reward.id)

    def test_another_child_cannot_claim_it(self, db, provider, children):
        from app.services.screen_time import ScreenTimeRewardNotOwnedError, claim_reward

        reward = self._earned(db, provider)
        with pytest.raises(ScreenTimeRewardNotOwnedError):
            claim_reward(db, "child2", reward.id)

    def test_yesterdays_reward_can_no_longer_be_claimed(self, db, provider, children):
        from app.services.screen_time import ScreenTimeRewardUnavailableError, claim_reward

        reward = self._earned(db, provider)
        reward.reward_date = _today() - timedelta(days=1)
        db.commit()
        with pytest.raises(ScreenTimeRewardUnavailableError):
            claim_reward(db, "child1", reward.id)

    def test_an_unclaimed_reward_cannot_be_granted(self, db, provider, children):
        from app.services.screen_time import ScreenTimeRewardUnavailableError, grant_reward

        reward = self._earned(db, provider)
        with pytest.raises(ScreenTimeRewardUnavailableError):
            grant_reward(db, reward.id)

    def test_an_old_claimed_reward_still_shows_up_for_the_parent(self, db, provider, children):
        from app.services.screen_time import ADMIN_HISTORY_DAYS, claim_reward, list_recent_rewards

        reward = self._earned(db, provider)
        claim_reward(db, "child1", reward.id)
        reward.reward_date = _today() - timedelta(days=ADMIN_HISTORY_DAYS + 5)
        db.commit()

        assert [r.id for r in list_recent_rewards(db)] == [reward.id]


class TestAutomaticGrant:
    """ADR-0046 step 3: claiming a reward whose provider has a reachable module grants
    it for real, immediately. Everything else about claiming stays exactly as step 1
    left it -- these tests never touch an already-passing TestClaimAndGrant test."""

    def _earned(self, db, provider):
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        _rule(db, provider)
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)
        return _rewards(db)[0]

    @pytest.fixture
    def configured(self, monkeypatch):
        monkeypatch.setattr(settings, "familylink_provider_url", "http://kids-tada-familylink:8004")

    def test_not_configured_leaves_the_reward_merely_claimed(self, db, provider, children):
        from app.services.screen_time import claim_reward, reward_status

        # No `configured` fixture here: familylink_provider_url is "" by default,
        # same as every household that has never set up the module.
        reward = self._earned(db, provider)

        assert reward_status(claim_reward(db, "child1", reward.id)) == "claimed"

    def test_a_successful_grant_marks_it_granted_immediately(self, db, provider, children, configured, monkeypatch):
        from app.services.screen_time import claim_reward, reward_status

        calls = []
        monkeypatch.setattr(
            httpx, "post",
            lambda url, json, timeout: (calls.append((url, json, timeout)), _grant_response(200))[1],
        )
        reward = self._earned(db, provider)

        result = claim_reward(db, "child1", reward.id)

        assert reward_status(result) == "granted"
        assert result.granted_at is not None
        [(url, payload, _timeout)] = calls
        assert url == "http://kids-tada-familylink:8004/grant"
        assert payload == {
            "reward_id": str(reward.id), "child": "child1",
            "device": "Tablette", "app": "Minecraft", "minutes": 20,
            "device_id": None, "app_package": None, "allow_outside_hours": False,
        }

    def test_a_rule_created_from_the_catalog_passes_its_real_ids_to_the_grant_call(
        self, db, provider, children, configured, monkeypatch,
    ):
        """A rule created from the live Family Link dropdown stores the real device/app
        ids (ADR-0046 follow-up); sync_rewards copies them onto the reward, and the
        automatic-grant call must carry them so the module skips its own .env lookup."""
        from app.services.screen_time import claim_reward, create_rule
        from app.services.tasks import complete_task

        calls = []
        monkeypatch.setattr(
            httpx, "post",
            lambda url, json, timeout: (calls.append((url, json, timeout)), _grant_response(200))[1],
        )
        _setup_evening_list(provider)
        create_rule(
            db, "child1", provider.list_groups(next(c for c in settings.children if c.id == "child1")),
            ["soir"], "Tablette", "Minecraft", 20,
            family_link_device_id="device-1", family_link_app_package="com.example.minecraft",
        )
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)
        reward = _rewards(db)[0]

        claim_reward(db, "child1", reward.id)

        [(_url, payload, _timeout)] = calls
        assert payload["device_id"] == "device-1"
        assert payload["app_package"] == "com.example.minecraft"

    def test_an_unreachable_module_leaves_it_merely_claimed_not_an_error(
        self, db, provider, children, configured, monkeypatch,
    ):
        from app.services.screen_time import claim_reward, reward_status

        monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))
        reward = self._earned(db, provider)

        result = claim_reward(db, "child1", reward.id)  # must not raise

        assert reward_status(result) == "claimed"

    def test_a_rejected_grant_leaves_it_merely_claimed(self, db, provider, children, configured, monkeypatch):
        from app.services.screen_time import claim_reward, reward_status

        monkeypatch.setattr(httpx, "post", lambda *a, **k: _grant_response(422, {"detail": "unknown app"}))
        reward = self._earned(db, provider)

        result = claim_reward(db, "child1", reward.id)

        assert reward_status(result) == "claimed"

    def test_a_steam_reward_is_granted_through_the_steam_module(self, db, provider, children, monkeypatch):
        """ADR-0048: same contract, its own module and its own switch."""
        from app.services.screen_time import claim_reward, create_rule, reward_status
        from app.services.tasks import complete_task

        monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
        calls = []
        monkeypatch.setattr(
            httpx, "post",
            lambda url, json, timeout: (calls.append((url, json)), _grant_response(200))[1],
        )
        _setup_evening_list(provider)
        create_rule(
            db, "child1", provider.list_groups(next(c for c in settings.children if c.id == "child1")),
            ["soir"], "PC", "Minecraft", 20, provider="steam",
        )
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)

        result = claim_reward(db, "child1", _rewards(db)[0].id)

        assert reward_status(result) == "granted"
        [(url, payload)] = calls
        assert url == "http://kids-tada-steam:8005/grant"
        assert (payload["child"], payload["minutes"]) == ("child1", 20)

    def test_the_family_link_switch_does_not_turn_steam_on(self, db, provider, children, configured, monkeypatch):
        """Each provider has its own switch: FAMILYLINK_PROVIDER_URL set and
        STEAM_PROVIDER_URL empty leaves a Steam reward in the manual list."""
        from app.services.screen_time import claim_reward, create_rule, reward_status
        from app.services.tasks import complete_task

        monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("no module should be called"))
        _setup_evening_list(provider)
        create_rule(
            db, "child1", provider.list_groups(next(c for c in settings.children if c.id == "child1")),
            ["soir"], "PC", None, 20, provider="steam",
        )
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)

        assert reward_status(claim_reward(db, "child1", _rewards(db)[0].id)) == "claimed"

    def _steam_reward(self, db, provider, monkeypatch, responses):
        """A claimed Steam reward, with the Steam module answering `responses` in order."""
        from app.services.screen_time import claim_reward, create_rule
        from app.services.tasks import complete_task

        monkeypatch.setattr(settings, "steam_provider_url", "http://kids-tada-steam:8005")
        calls = []
        monkeypatch.setattr(
            httpx, "post", lambda url, json, timeout: (calls.append(json), responses.pop(0))[1],
        )
        _setup_evening_list(provider)
        create_rule(
            db, "child1", provider.list_groups(next(c for c in settings.children if c.id == "child1")),
            ["soir"], "PC", None, 20, provider="steam",
        )
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)
        return claim_reward(db, "child1", _rewards(db)[0].id), calls

    def test_a_day_with_no_steam_hours_puts_the_reward_on_hold(self, db, provider, children, monkeypatch):
        """ADR-0048: the module refuses with a code; the reward waits for a parent's decision."""
        from app.services.screen_time import reward_status

        held = _grant_response(409, {"detail": {"code": "not_playable_today", "message": "no hours"}})
        reward, _ = self._steam_reward(db, provider, monkeypatch, [held])
        assert reward_status(reward) == "on_hold" and reward.held_reason == "not_playable_today"

    def test_a_parent_override_grants_it_with_hours_opened(self, db, provider, children, monkeypatch):
        from app.services.screen_time import list_recent_rewards, override_reward, reward_status

        held = _grant_response(409, {"detail": {"code": "not_playable_today", "message": "no hours"}})
        reward, calls = self._steam_reward(db, provider, monkeypatch, [held, _grant_response(200)])
        assert [r.id for r in list_recent_rewards(db) if reward_status(r) == "on_hold"] == [reward.id]

        result = override_reward(db, reward.id)

        assert reward_status(result) == "granted"
        assert [c["allow_outside_hours"] for c in calls] == [False, True]

    def test_a_parent_declines_it_and_it_leaves_the_to_grant_list(self, db, provider, children, monkeypatch):
        from app.services.screen_time import (
            ScreenTimeRewardUnavailableError,
            decline_reward,
            grant_reward,
            list_recent_rewards,
            list_todays_rewards,
            reward_status,
        )

        held = _grant_response(409, {"detail": {"code": "not_playable_today", "message": "no hours"}})
        reward, _ = self._steam_reward(db, provider, monkeypatch, [held])

        assert reward_status(decline_reward(db, reward.id)) == "declined"
        assert [reward_status(r) for r in list_todays_rewards(db, "child1")] == ["declined"]  # the kiosk sees it
        with pytest.raises(ScreenTimeRewardUnavailableError):
            grant_reward(db, reward.id)
        assert all(reward_status(r) == "declined" for r in list_recent_rewards(db))

    def test_any_other_409_is_still_a_plain_failure(self, db, provider, children, monkeypatch):
        from app.services.screen_time import reward_status

        reward, _ = self._steam_reward(db, provider, monkeypatch, [_grant_response(409, {"detail": "nope"})])
        assert reward_status(reward) == "claimed" and reward.held_reason is None

    def test_attempt_automatic_grant_is_what_admins_manual_grant_would_also_set(
        self, db, provider, children, configured, monkeypatch,
    ):
        """Confirms the automatic path reuses grant_reward rather than its own
        copy of "mark granted" -- so Admin's history, timestamps and idempotency
        all behave identically whichever way a reward got granted."""
        from app.services.screen_time import (
            ScreenTimeRewardUnavailableError,
            attempt_automatic_grant,
            claim_reward,
            grant_reward,
        )

        monkeypatch.setattr(httpx, "post", lambda *a, **k: _grant_response(200))
        reward = self._earned(db, provider)
        claim_reward(db, "child1", reward.id)

        assert attempt_automatic_grant(db, reward) is False  # already granted, not granted twice
        with pytest.raises(ScreenTimeRewardUnavailableError):
            grant_reward(db, reward.id)  # Admin can no longer grant it either


class TestRules:
    def test_a_rule_must_target_one_of_the_childs_own_lists(self, db, provider, children):
        from app.services.screen_time import UnknownTaskListError

        provider.add_task("child2", "x", "X", section="liste-de-child2")
        _setup_evening_list(provider)
        with pytest.raises(UnknownTaskListError):
            _rule(db, provider, list_id="liste-de-child2")

    def test_the_label_comes_from_the_list_not_the_request(self, db, provider, children):
        provider.tasks_by_child["child1"] = [
            ProviderTask(id="a", title="A", section_label="Le soir", section_id="soir"),
        ]
        assert _rule(db, provider).task_list_label == "Le soir"

    @pytest.mark.parametrize("minutes", [0, -5, 601])
    def test_minutes_must_be_sensible(self, db, provider, children, minutes):
        _setup_evening_list(provider)
        with pytest.raises(ValueError):
            _rule(db, provider, minutes=minutes)

    def test_the_provider_must_be_a_known_one_and_is_copied_onto_the_reward(self, db, provider, children):
        from app.services.screen_time import UnknownProviderError, create_rule
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        groups = provider.list_groups(settings.children[0])
        with pytest.raises(UnknownProviderError):
            create_rule(db, "child1", groups, ["soir"], "Tablette", None, 20, provider="xbox")

        assert create_rule(db, "child1", groups, ["soir"], "Tablette", None, 20, provider="family_link").provider == "family_link"
        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)
        assert _rewards(db)[0].provider == "family_link"

    def test_device_is_required_and_app_is_optional(self, db, provider, children):
        from app.services.screen_time import create_rule

        _setup_evening_list(provider)
        groups = provider.list_groups(settings.children[0])
        with pytest.raises(ValueError):
            create_rule(db, "child1", groups, ["soir"], "  ", None, 20)
        assert create_rule(db, "child1", groups, ["soir"], "Tablette", "  ", 20).app is None


class TestAppChoices:
    """The child picks which app gets the time, when a rule names more than one option
    (ADR-0046 follow-up: catalog-created rules only)."""

    MINECRAFT: ClassVar = {"package": "com.example.minecraft", "label": "Minecraft"}
    YOUTUBE: ClassVar = {"package": "com.example.youtube", "label": "YouTube"}

    def _rule_with_choices(self, db, provider, app_choices=(), offer_whole_device=False, **kwargs):
        from app.services.screen_time import AppChoice, create_rule

        _setup_evening_list(provider)
        return create_rule(
            db, "child1", provider.list_groups(settings.children[0]), ["soir"], "Tablette", None, 20,
            app_choices=[AppChoice(**c) for c in app_choices], offer_whole_device=offer_whole_device, **kwargs,
        )

    def _earn(self, db):
        from app.services.tasks import complete_task

        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)
        return _rewards(db)[0]

    def test_rule_app_choices_falls_back_to_the_old_single_app_dropdown(self, db, provider, children):
        """A rule created with PR #76's single-app dropdown (family_link_app_package set,
        no app_choices) still reads as a one-item menu -- nothing to migrate."""
        from app.services.screen_time import AppChoice, _rule_app_choices, create_rule

        _setup_evening_list(provider)
        rule = create_rule(
            db, "child1", provider.list_groups(settings.children[0]), ["soir"], "Tablette", "Minecraft", 20,
            family_link_app_package="com.example.minecraft",
        )

        assert _rule_app_choices(rule) == [AppChoice("com.example.minecraft", "Minecraft")]

    def test_zero_effective_options_is_todays_unchanged_path(self, db, provider, children):
        """A plain free-text rule, with no app_choices and no whole-device flag at all,
        behaves exactly as it did before this feature existed."""
        _setup_evening_list(provider)
        _rule(db, provider, app="Minecraft")
        reward = self._earn(db)

        assert reward.app == "Minecraft"
        assert reward.family_link_app_package is None
        assert reward.family_link_app_choices is None

    def test_one_effective_option_is_auto_resolved_no_picker_needed(self, db, provider, children):
        self._rule_with_choices(db, provider, app_choices=[self.MINECRAFT])
        reward = self._earn(db)

        assert (reward.app, reward.family_link_app_package) == ("Minecraft", "com.example.minecraft")
        assert reward.family_link_app_choices is None

    def test_whole_device_alone_with_no_apps_is_also_auto_resolved(self, db, provider, children):
        self._rule_with_choices(db, provider, offer_whole_device=True)
        reward = self._earn(db)

        assert (reward.app, reward.family_link_app_package) == (None, None)
        assert reward.family_link_app_choices is None

    def test_two_or_more_options_leaves_the_reward_unresolved_for_the_kiosk_to_pick(self, db, provider, children):
        self._rule_with_choices(db, provider, app_choices=[self.MINECRAFT, self.YOUTUBE], offer_whole_device=True)
        reward = self._earn(db)

        assert (reward.app, reward.family_link_app_package) == (None, None)
        assert reward.family_link_offer_whole_device is True
        from app.services.screen_time import decode_app_choices

        assert [c.package for c in decode_app_choices(reward.family_link_app_choices)] == [
            "com.example.minecraft", "com.example.youtube",
        ]

    def test_claiming_with_a_listed_app_resolves_it(self, db, provider, children):
        from app.services.screen_time import claim_reward

        self._rule_with_choices(db, provider, app_choices=[self.MINECRAFT, self.YOUTUBE])
        reward = self._earn(db)

        result = claim_reward(db, "child1", reward.id, chosen_app_package="com.example.youtube")

        assert (result.app, result.family_link_app_package) == ("YouTube", "com.example.youtube")

    def test_claiming_with_whole_device_resolves_to_no_app(self, db, provider, children):
        from app.services.screen_time import claim_reward

        self._rule_with_choices(db, provider, app_choices=[self.MINECRAFT], offer_whole_device=True)
        reward = self._earn(db)

        result = claim_reward(db, "child1", reward.id, chosen_whole_device=True)

        assert (result.app, result.family_link_app_package) == (None, None)

    def test_claiming_with_an_unlisted_app_is_refused_and_claims_nothing(self, db, provider, children):
        from app.services.screen_time import (
            InvalidScreenTimeChoiceError,
            claim_reward,
            reward_status,
        )

        self._rule_with_choices(db, provider, app_choices=[self.MINECRAFT, self.YOUTUBE])
        reward = self._earn(db)

        with pytest.raises(InvalidScreenTimeChoiceError):
            claim_reward(db, "child1", reward.id, chosen_app_package="com.evil.app")

        assert reward_status(_rewards(db)[0]) == "pending"  # not claimed by the bad attempt

        # A valid choice afterward still works.
        result = claim_reward(db, "child1", reward.id, chosen_app_package="com.example.minecraft")
        assert result.family_link_app_package == "com.example.minecraft"

    def test_claiming_whole_device_when_it_was_not_offered_is_refused(self, db, provider, children):
        from app.services.screen_time import InvalidScreenTimeChoiceError, claim_reward

        self._rule_with_choices(db, provider, app_choices=[self.MINECRAFT, self.YOUTUBE], offer_whole_device=False)
        reward = self._earn(db)

        with pytest.raises(InvalidScreenTimeChoiceError):
            claim_reward(db, "child1", reward.id, chosen_whole_device=True)

    def test_a_claim_choice_is_ignored_when_the_reward_never_had_one(self, db, provider, children):
        """Fewer than 2 effective options: nothing to choose, so a stray client-sent
        choice (e.g. a stale kiosk tab) changes nothing."""
        from app.services.screen_time import claim_reward

        self._rule_with_choices(db, provider, app_choices=[self.MINECRAFT])
        reward = self._earn(db)

        result = claim_reward(db, "child1", reward.id, chosen_app_package="com.example.youtube")

        assert result.family_link_app_package == "com.example.minecraft"  # unchanged, pre-resolved at sync time


class TestMultipleLists:
    """A rule can require several lists at once -- earned only once every task of every
    one of them is done today (ADR-0046 follow-up). `_setup_evening_list` gives two real
    lists with tasks today: "soir" (devoirs, dents) and "matin" (lit)."""

    def test_earned_only_once_every_targeted_list_is_done(self, db, provider, children):
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        _rule(db, provider, list_ids=["soir", "matin"])

        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)
        assert _rewards(db) == []  # "soir" alone isn't enough

        complete_task(db, "child1", _occ("lit"), coin_value=1)
        [reward] = _rewards(db)
        assert reward.task_list_id == "soir" and reward.task_list_label == "soir"

    def test_a_list_with_no_tasks_today_does_not_block_the_reward(self, db, provider, children):
        from app.services.screen_time import TaskListRef, create_rule, decode_task_lists
        from app.services.task_provider import TaskGroup
        from app.services.tasks import complete_task

        _setup_evening_list(provider)
        provider.extra_groups["child1"] = [TaskGroup(id="mercredi-seul", label="mercredi-seul", title="mercredi-seul")]
        groups = provider.list_groups(settings.children[0])
        rule = create_rule(db, "child1", groups, ["soir", "mercredi-seul"], "Tablette", None, 20)
        assert decode_task_lists(rule.extra_task_lists) == [TaskListRef("mercredi-seul", "mercredi-seul")]

        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)

        [reward] = _rewards(db)  # "mercredi-seul" has no tasks today -- skipped, not a blocker
        assert reward.task_list_id == "soir"

    def test_a_rule_whose_every_list_is_inactive_today_never_earns(self, db, provider, children):
        from app.services.screen_time import create_rule
        from app.services.task_provider import TaskGroup

        provider.extra_groups["child1"] = [TaskGroup(id="mercredi-seul", label="mercredi-seul", title="mercredi-seul")]
        groups = provider.list_groups(settings.children[0])
        create_rule(db, "child1", groups, ["mercredi-seul"], "Tablette", None, 20)

        from app.services.tasks import get_todays_tasks

        get_todays_tasks(db, "child1")  # triggers a sync poll with zero completions to check

        assert _rewards(db) == []

    def test_create_rule_rejects_an_empty_list_selection(self, db, provider, children):
        from app.services.screen_time import create_rule

        _setup_evening_list(provider)
        groups = provider.list_groups(settings.children[0])
        with pytest.raises(ValueError):
            create_rule(db, "child1", groups, [], "Tablette", None, 20)

    def test_create_rule_rejects_an_unknown_list_among_several(self, db, provider, children):
        from app.services.screen_time import UnknownTaskListError, create_rule

        _setup_evening_list(provider)
        groups = provider.list_groups(settings.children[0])
        with pytest.raises(UnknownTaskListError):
            create_rule(db, "child1", groups, ["soir", "no-such-list"], "Tablette", None, 20)


class TestRewardsInSeveralPlaces:
    """ADR-0066: one finished list, one tap, time on Windows and in Steam."""

    @pytest.fixture
    def modules(self, monkeypatch):
        """Both modules on; `answers` says what each /grant returns (200 unless told)."""
        monkeypatch.setattr(settings, "steam_provider_url", "http://steam")
        monkeypatch.setattr(settings, "familysafety_provider_url", "http://windows")
        answers, calls = {}, []

        def post(url, json, timeout):
            place = url.removeprefix("http://").removesuffix("/grant")
            calls.append((place, json["minutes"]))
            answer = answers.get(place, _grant_response(200))
            if isinstance(answer, Exception):
                raise answer
            return answer

        monkeypatch.setattr(httpx, "post", post)
        return answers, calls

    def _rule(self, db, provider, **kw):
        from app.services.screen_time import ExtraTarget, create_rule

        _setup_evening_list(provider)
        groups = provider.list_groups(next(c for c in settings.children if c.id == "child1"))
        kw.setdefault("also", [ExtraTarget("family_safety", "PC", None, 20)])
        return create_rule(db, "child1", groups, ["soir"], "PC", "Minecraft", 15, provider="steam", **kw)

    def _finish(self, db):
        from app.services.tasks import complete_task

        complete_task(db, "child1", _occ("devoirs"), coin_value=1)
        complete_task(db, "child1", _occ("dents"), coin_value=1)

    def _statuses(self, db):
        from app.services.screen_time import reward_status

        db.expire_all()
        return {r.provider: reward_status(r) for r in _rewards(db)}

    def test_one_tap_grants_both_the_computer_first(self, db, provider, children, modules):
        from app.services.screen_time import claim_reward

        _, calls = modules
        self._rule(db, provider)
        self._finish(db)
        rewards = _rewards(db)
        assert len(rewards) == 2 and len({r.bundle_id for r in rewards}) == 1

        tapped = next(r for r in rewards if r.provider == "steam")
        assert claim_reward(db, "child1", tapped.id).id == tapped.id

        assert calls == [("windows", 20), ("steam", 15)]
        assert self._statuses(db) == {"steam": "granted", "family_safety": "granted"}

    @pytest.mark.parametrize("answer,status", [
        (_grant_response(502), "claimed"),
        (httpx.ConnectError("down"), "claimed"),
        (RuntimeError("bug"), "claimed"),
        (_grant_response(409, {"detail": {"code": "locked_by_parent"}}), "on_hold"),
    ])
    def test_one_part_failing_never_costs_the_other(self, db, provider, children, modules, answer, status):
        from app.services.screen_time import claim_reward

        modules[0]["windows"] = answer
        self._rule(db, provider)
        self._finish(db)
        claim_reward(db, "child1", _rewards(db)[0].id)

        assert self._statuses(db) == {"steam": "granted", "family_safety": status}

    def test_the_second_tap_of_a_double_tap_is_refused(self, db, provider, children, modules):
        from app.services.screen_time import ScreenTimeRewardUnavailableError, claim_reward

        self._rule(db, provider)
        self._finish(db)
        for i, r in enumerate(_rewards(db)):
            if i == 0:
                claim_reward(db, "child1", r.id)
            else:
                with pytest.raises(ScreenTimeRewardUnavailableError):
                    claim_reward(db, "child1", r.id)
        assert len(modules[1]) == 2

    def test_a_withdrawn_part_is_not_claimed(self, db, provider, children, modules):
        from app.services.screen_time import claim_reward, list_rules, update_rule

        self._rule(db, provider)
        self._finish(db)
        windows = next(r for r in list_rules(db) if r.provider == "family_safety")
        update_rule(db, windows.id, "PC", None, 20, active=False)
        claim_reward(db, "child1", next(r for r in _rewards(db) if r.provider == "steam").id)

        assert self._statuses(db) == {"steam": "granted"}  # the other one is gone from today

    def test_a_part_with_an_app_to_pick_waits_for_its_own_tap(self, db, provider, children, modules):
        from app.services.screen_time import AppChoice, ExtraTarget, claim_reward, create_rule

        _setup_evening_list(provider)
        create_rule(
            db, "child1", provider.list_groups(next(c for c in settings.children if c.id == "child1")),
            ["soir"], "Tablette", None, 15, app_choices=[AppChoice("a", "A"), AppChoice("b", "B")],
            also=[ExtraTarget("steam", "PC", None, 15)],
        )
        self._finish(db)
        by_provider = {r.provider: r.id for r in _rewards(db)}
        claim_reward(db, "child1", by_provider["steam"])
        assert self._statuses(db) == {"steam": "granted", "family_link": "pending"}
        claim_reward(db, "child1", by_provider["family_link"], chosen_app_package="b")
        assert self._statuses(db)["family_link"] == "claimed"  # no Family Link module here

    def test_tapping_the_part_with_a_choice_claims_the_rest_too(self, db, provider, children, modules):
        from app.services.screen_time import AppChoice, ExtraTarget, claim_reward, create_rule

        _setup_evening_list(provider)
        create_rule(
            db, "child1", provider.list_groups(next(c for c in settings.children if c.id == "child1")),
            ["soir"], "Tablette", None, 15, app_choices=[AppChoice("a", "A"), AppChoice("b", "B")],
            also=[ExtraTarget("steam", "PC", None, 15)],
        )
        self._finish(db)
        by_provider = {r.provider: r.id for r in _rewards(db)}
        claim_reward(db, "child1", by_provider["family_link"], chosen_app_package="b")
        assert self._statuses(db) == {"steam": "granted", "family_link": "claimed"}

    def test_two_separate_rules_still_need_two_taps(self, db, provider, children, modules):
        from app.services.screen_time import claim_reward, create_rule

        self._rule(db, provider, also=[])
        groups = provider.list_groups(next(c for c in settings.children if c.id == "child1"))
        create_rule(db, "child1", groups, ["soir"], "PC", None, 15, provider="family_safety")
        self._finish(db)
        claim_reward(db, "child1", _rewards(db)[0].id)
        assert self._statuses(db) == {"steam": "granted", "family_safety": "pending"}

    def test_a_bad_extra_part_creates_nothing(self, db, provider, children):
        from app.services.screen_time import (
            DuplicateProviderError,
            ExtraTarget,
            UnknownProviderError,
            list_rules,
        )

        for target, error in (
            (ExtraTarget("steam", "PC", None, 15), DuplicateProviderError),
            (ExtraTarget("xbox", "PC", None, 15), UnknownProviderError),
            (ExtraTarget("family_safety", "PC", None, 0), ValueError),
            (ExtraTarget("family_safety", " ", None, 15), ValueError),
        ):
            with pytest.raises(error):
                self._rule(db, provider, also=[target])
        assert list_rules(db) == []

    def test_an_existing_rule_can_be_extended_the_day_it_was_earned(self, db, provider, children, modules):
        from app.services.screen_time import (
            DuplicateProviderError,
            ExtraTarget,
            RuleNotFoundError,
            claim_reward,
            extend_rule,
        )
        from app.services.tasks import get_todays_tasks

        rule = self._rule(db, provider, also=[])
        assert rule.bundle_id is None
        self._finish(db)
        windows = ExtraTarget("family_safety", "PC", None, 20)
        linked = extend_rule(db, rule.id, windows)
        assert (linked.task_list_id, linked.bundle_id) == ("soir", rule.bundle_id)
        with pytest.raises(DuplicateProviderError):
            extend_rule(db, linked.id, windows)
        with pytest.raises(RuleNotFoundError):
            extend_rule(db, 999, windows)

        get_todays_tasks(db, "child1")  # the next poll earns the new part
        claim_reward(db, "child1", _rewards(db)[0].id)
        assert self._statuses(db) == {"steam": "granted", "family_safety": "granted"}

    def test_deleting_one_part_leaves_the_other(self, db, provider, children):
        from app.services.screen_time import delete_rule, list_rules

        rule = self._rule(db, provider)
        delete_rule(db, rule.id)
        assert [r.provider for r in list_rules(db)] == ["family_safety"]

    def test_a_parent_can_open_a_pc_they_locked(self, db, provider, children, modules):
        from app.services.screen_time import claim_reward, override_reward

        modules[0]["windows"] = _grant_response(409, {"detail": {"code": "locked_by_parent"}})
        self._rule(db, provider)
        self._finish(db)
        claim_reward(db, "child1", _rewards(db)[0].id)
        modules[0].clear()
        held = next(r for r in _rewards(db) if r.provider == "family_safety")
        assert held.held_reason == "locked_by_parent"
        override_reward(db, held.id)
        assert self._statuses(db)["family_safety"] == "granted"
