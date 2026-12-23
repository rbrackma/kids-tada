"""Grant/restore logic, run entirely against a fake Family Link client --
nothing here ever makes a real network call.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import FamilyLinkChildConfig
from app.models import Grant
from app.services import grants as grants_module
from app.services.grants import (
    UnknownAppError,
    UnknownChildError,
    UnknownDeviceError,
    grant_reward,
    restore_due_grants,
)


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class FakeClient:
    def __init__(self, usage_limits: dict[str, dict] | None = None):
        self.usage_limits = usage_limits or {}
        self.set_limit_calls: list[tuple[str, str, int | None]] = []
        self.bonus_calls: list[tuple[str, str, int]] = []
        self.next_override_id = "override-1"

    def get_app_usage_limit(self, child_id, package_name):
        return self.usage_limits.get(package_name)

    def set_app_limit(self, child_id, package_name, minutes):
        self.set_limit_calls.append((child_id, package_name, minutes))
        self.usage_limits[package_name] = {"dailyUsageLimitMins": minutes, "enabled": True} if minutes else None

    def grant_bonus_time(self, child_id, device_id, minutes):
        self.bonus_calls.append((child_id, device_id, minutes))
        return self.next_override_id


CHILD = FamilyLinkChildConfig(
    id="child1",
    person_id="person-1",
    devices={"tablette": "device-1"},
    apps={"minecraft": "com.example.minecraft"},
)


@pytest.fixture(autouse=True)
def configured_child(monkeypatch):
    monkeypatch.setattr(type(grants_module.settings), "child", lambda self, child_id: CHILD if child_id == "child1" else None)
    monkeypatch.setattr(grants_module.settings, "familylink_timezone", "Europe/Paris")


def test_app_reward_raises_the_limit_by_the_granted_minutes(db):
    client = FakeClient(usage_limits={"com.example.minecraft": {"dailyUsageLimitMins": 20, "enabled": True}})

    grant = grant_reward(
        db, client, reward_id="r1", child_id="child1", minutes=15,
        device_label="Tablette", app_label="Minecraft",
    )

    assert client.set_limit_calls == [("person-1", "com.example.minecraft", 35)]
    assert grant.original_limit_minutes == 20
    assert grant.restore_at is not None


def test_app_reward_with_no_prior_limit_restores_to_none_not_zero(db):
    client = FakeClient()  # no entry at all for the package

    grant = grant_reward(
        db, client, reward_id="r2", child_id="child1", minutes=10,
        device_label="Tablette", app_label="Minecraft",
    )

    assert client.set_limit_calls == [("person-1", "com.example.minecraft", 10)]
    assert grant.original_limit_minutes is None


def test_device_reward_grants_bonus_time_and_needs_no_restore(db):
    client = FakeClient()

    grant = grant_reward(
        db, client, reward_id="r3", child_id="child1", minutes=20, device_label="Tablette",
    )

    assert client.bonus_calls == [("person-1", "device-1", 20)]
    assert client.set_limit_calls == []
    assert grant.app_package is None
    assert grant.restore_at is None


def test_regranting_the_same_reward_id_is_a_no_op(db):
    client = FakeClient()
    grant_reward(db, client, reward_id="r4", child_id="child1", minutes=5, device_label="Tablette")

    grant_reward(db, client, reward_id="r4", child_id="child1", minutes=999, device_label="Tablette")

    assert client.bonus_calls == [("person-1", "device-1", 5)]  # not called again


def test_unknown_child_is_reported_clearly(db):
    client = FakeClient()

    with pytest.raises(UnknownChildError):
        grant_reward(db, client, reward_id="r5", child_id="no-such-child", minutes=5, device_label="Tablette")


def test_unknown_device_label_is_reported_clearly(db):
    client = FakeClient()

    with pytest.raises(UnknownDeviceError):
        grant_reward(db, client, reward_id="r6", child_id="child1", minutes=5, device_label="Unknown Device")


def test_unknown_app_label_is_reported_clearly(db):
    client = FakeClient()

    with pytest.raises(UnknownAppError):
        grant_reward(
            db, client, reward_id="r7", child_id="child1", minutes=5,
            device_label="Tablette", app_label="Unknown App",
        )


def test_an_explicit_app_package_skips_label_resolution_entirely(db):
    """The catalog-dropdown path: a real package name works even for an app
    with no entry at all among the names kept with the link (and even a mismatched
    label), because it's never looked up."""
    client = FakeClient(usage_limits={"com.other.app": {"dailyUsageLimitMins": 10, "enabled": True}})

    grant = grant_reward(
        db, client, reward_id="r8", child_id="child1", minutes=5,
        device_label="Tablette", app_label="Not Configured At All", app_package="com.other.app",
    )

    assert client.set_limit_calls == [("person-1", "com.other.app", 15)]
    assert grant.app_package == "com.other.app"


def test_an_explicit_device_id_skips_label_resolution_entirely(db):
    client = FakeClient()

    grant = grant_reward(
        db, client, reward_id="r9", child_id="child1", minutes=5,
        device_label="Not Configured At All", device_id="device-xyz",
    )

    assert client.bonus_calls == [("person-1", "device-xyz", 5)]
    assert grant.device_id == "device-xyz"


def test_restore_puts_back_only_due_app_grants(db):
    client = FakeClient()
    past = Grant(
        reward_id="due", child_id="child1", app_package="com.example.minecraft", minutes=10,
        original_limit_minutes=20, restore_at=utcnow() - timedelta(minutes=1),
    )
    future = Grant(
        reward_id="not-due-yet", child_id="child1", app_package="com.example.minecraft", minutes=10,
        original_limit_minutes=20, restore_at=utcnow() + timedelta(hours=1),
    )
    device_grant = Grant(reward_id="device", child_id="child1", device_id="device-1", minutes=10)
    db.add_all([past, future, device_grant])
    db.commit()

    restored = restore_due_grants(db, client)

    assert [g.reward_id for g in restored] == ["due"]
    assert client.set_limit_calls == [("person-1", "com.example.minecraft", 20)]
    assert db.get(Grant, "due").restored_at is not None
    assert db.get(Grant, "not-due-yet").restored_at is None


def test_restore_does_not_repeat_an_already_restored_grant(db):
    client = FakeClient()
    already = Grant(
        reward_id="already", child_id="child1", app_package="com.example.minecraft", minutes=10,
        original_limit_minutes=20, restore_at=utcnow() - timedelta(hours=1),
        restored_at=utcnow() - timedelta(minutes=30),
    )
    db.add(already)
    db.commit()

    restored = restore_due_grants(db, client)

    assert restored == []
    assert client.set_limit_calls == []
