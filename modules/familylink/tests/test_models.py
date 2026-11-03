from datetime import datetime, timedelta

from app.models import Grant


def test_app_grant_round_trips_with_original_limit(db):
    grant = Grant(
        reward_id="reward-1",
        child_id="child1",
        app_package="com.example.app",
        minutes=20,
        original_limit_minutes=20,
        restore_at=datetime.now() + timedelta(hours=1),
    )
    db.add(grant)
    db.commit()

    fetched = db.get(Grant, "reward-1")
    assert fetched.child_id == "child1"
    assert fetched.app_package == "com.example.app"
    assert fetched.device_id is None
    assert fetched.original_limit_minutes == 20
    assert fetched.restored_at is None


def test_app_grant_with_no_prior_limit_stores_none_not_missing(db):
    """None means "the app had no limit before this grant" -- itself a value
    to restore to, not an unset field (see the model's docstring)."""
    grant = Grant(
        reward_id="reward-2",
        child_id="child1",
        app_package="com.example.app",
        minutes=15,
        original_limit_minutes=None,
        restore_at=datetime.now() + timedelta(hours=1),
    )
    db.add(grant)
    db.commit()

    fetched = db.get(Grant, "reward-2")
    assert fetched.original_limit_minutes is None
    assert fetched.restore_at is not None


def test_device_grant_leaves_restore_fields_unused(db):
    grant = Grant(
        reward_id="reward-3",
        child_id="child1",
        device_id="device-abc",
        minutes=30,
    )
    db.add(grant)
    db.commit()

    fetched = db.get(Grant, "reward-3")
    assert fetched.app_package is None
    assert fetched.device_id == "device-abc"
    assert fetched.original_limit_minutes is None
    assert fetched.restore_at is None


def test_reward_id_is_the_primary_key(db):
    db.add(Grant(reward_id="reward-4", child_id="child1", device_id="device-abc", minutes=5))
    db.commit()

    assert db.get(Grant, "reward-4") is not None
    assert db.get(Grant, "does-not-exist") is None
