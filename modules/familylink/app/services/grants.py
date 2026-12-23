"""Granting and restoring screen-time rewards in Family Link (ADR-0046 step 3).

An app reward raises `app_package`'s daily limit by `minutes` and must be put
back at midnight; a device reward grants Family Link's own bonus time
instead (confirmed device-wide, not per-app, in the step-2 spike) and needs
no restore -- Family Link expires bonus time on its own.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Grant
from app.services.familylink_client import FamilyLinkClient, next_midnight

logger = logging.getLogger("uvicorn.error")


class UnknownChildError(Exception):
    pass


class UnknownDeviceError(Exception):
    pass


class UnknownAppError(Exception):
    pass


def grant_reward(
    db: Session,
    client: FamilyLinkClient,
    *,
    reward_id: str,
    child_id: str,
    minutes: int,
    device_label: str,
    app_label: str | None = None,
    device_id: str | None = None,
    app_package: str | None = None,
) -> Grant:
    """Grants the reward, unless it already was -- `reward_id` is the
    primary key, so a retry of the same reward is a no-op (ADR-0046: "Each
    grant is keyed on reward_id").

    `device_label` and `app_label` are the free text a parent typed into
    ScreenTimeRule.device / .app in Admin (step 1) -- e.g. "Tablette" and
    "Minecraft" -- normally resolved here to the actual Family Link device
    id / app package name via this child's FAMILYLINK_CHILD_N_DEVICES /
    _APPS. When the caller already knows the real id (the rule was created
    from the live catalog dropdown instead of hand-typed), pass `device_id`
    / `app_package` directly and that lookup is skipped entirely -- this is
    what makes the dropdown path immune to a label that doesn't match
    what's in .env. An empty `app_label` (and no `app_package`) means the
    whole device, per the ADR (ScreenTimeRule: "empty means the whole
    device"), so it grants bonus time; `device_label` is required either
    way -- the app case does not need the device id for Google's API, but
    the ADR's /grant contract always names one, for the device reward case
    and for the kiosk card's own wording ("20 min on XYZ · tablet")."""
    existing = db.get(Grant, reward_id)
    if existing is not None:
        logger.info("Reward %s already granted at %s, not granting twice", reward_id, existing.granted_at)
        return existing

    child = settings.child(child_id)
    if child is None:
        raise UnknownChildError(f"Kiosk child {child_id!r} is not linked to a Family Link account (Admin)")

    if app_label or app_package:
        if not app_package:
            app_package = child.apps.get(app_label.strip().lower())
            if not app_package:
                raise UnknownAppError(
                    f"No app named {app_label!r} configured for child {child_id!r} (FAMILYLINK_CHILD_N_APPS)"
                )
        original = client.get_app_usage_limit(child.person_id, app_package)
        original_minutes = (original or {}).get("dailyUsageLimitMins")
        new_minutes = (original_minutes or 0) + minutes
        client.set_app_limit(child.person_id, app_package, new_minutes)
        grant = Grant(
            reward_id=reward_id,
            child_id=child_id,
            app_package=app_package,
            minutes=minutes,
            original_limit_minutes=original_minutes,
            restore_at=next_midnight(settings.familylink_timezone),
        )
    else:
        if not device_id:
            device_id = child.devices.get(device_label.strip().lower())
            if not device_id:
                raise UnknownDeviceError(
                    f"No device named {device_label!r} configured for child {child_id!r} "
                    f"(FAMILYLINK_CHILD_N_DEVICES)"
                )
        client.grant_bonus_time(child.person_id, device_id, minutes)
        grant = Grant(
            reward_id=reward_id, child_id=child_id, device_id=device_id, minutes=minutes,
        )

    db.add(grant)
    db.commit()
    return grant


def restore_due_grants(db: Session, client: FamilyLinkClient, now: datetime | None = None) -> list[Grant]:
    """Restores every app-reward grant whose restore_at has passed and that
    has not been restored yet. Called on a timer and once at start-up, so a
    crash between grant and restore is recovered -- "a reboot never leaves
    an app unlimited" (ADR-0046)."""
    now = now or datetime.now(UTC).replace(tzinfo=None)
    due = (
        db.query(Grant)
        .filter(Grant.app_package.isnot(None))
        .filter(Grant.restored_at.is_(None))
        .filter(Grant.restore_at <= now)
        .all()
    )
    restored = []
    for grant in due:
        child = settings.child(grant.child_id)
        if child is None:
            logger.warning(
                "Grant %s restore skipped: child %s no longer configured", grant.reward_id, grant.child_id
            )
            continue
        try:
            client.set_app_limit(child.person_id, grant.app_package, grant.original_limit_minutes)
        except Exception:
            logger.exception("Restoring grant %s failed, will retry next check", grant.reward_id)
            continue
        grant.restored_at = now
        db.commit()
        restored.append(grant)
        logger.info(
            "Restored %s's limit to %s minutes for grant %s",
            grant.app_package, grant.original_limit_minutes, grant.reward_id,
        )
    return restored
