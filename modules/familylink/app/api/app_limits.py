"""A child's apps in Family Link and their daily limits, for Admin (ADR-0082). Read when a parent
asks for them; nothing of the list is stored or logged.

A finished list can raise an app's limit until midnight (ADR-0046). `minutes` is then the limit
without that time, which is the one a parent sets, and `extra` what was added for today.
"""

from __future__ import annotations

import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_reader
from app.api.schedule import READ_BACK_DELAYS, _bad_gateway, _person
from app.core.config import settings
from app.db.session import get_db
from app.services import grants
from app.services.familylink_client import (
    FamilyLinkClient,
    FamilyLinkError,
    parse_app_limits,
    parse_usage,
)

router = APIRouter(prefix="/people/{child}", tags=["apps"])


class AppLimitIn(BaseModel):
    package: str = Field(min_length=1)
    minutes: int | None = Field(ge=1, le=1440)  # None: no limit of its own


class AppLimitsIn(BaseModel):
    limits: list[AppLimitIn] = Field(min_length=1, max_length=50)  # only the apps to change


def _apps(raw: dict) -> list[dict]:
    return parse_app_limits(raw, datetime.now(ZoneInfo(settings.familylink_timezone)).date())


def _out(db: Session, child: str, apps: list[dict]) -> dict:
    raised = grants.raised_apps(db, child)
    out = []
    for app in apps:
        extra = 0
        if app["package"] in raised and app["state"] == "limited":
            base, extra = raised[app["package"]]
            app = {**app, "minutes": base, "state": "free" if base is None else "limited"}
        out.append({**app, "extra": extra})
    return {"child": child, "apps": out}


@router.get("/apps")
def get_apps(
    child: str,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilyLinkClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    person = _person(child)
    try:
        return _out(db, child, _apps(client.get_apps_and_usage(person)))
    except FamilyLinkError as exc:
        raise _bad_gateway(exc) from exc


@router.get("/usage")
def get_usage(
    child: str,
    since: date,
    client: FamilyLinkClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """Seconds used per app and day, for the backend's stats (ADR-0088). Today is always there, also
    when nothing was used yet; an earlier day only if Google tells about it."""
    person = _person(child)
    try:
        days = parse_usage(client.get_apps_and_usage(person), since)
    except FamilyLinkError as exc:
        raise _bad_gateway(exc) from exc
    today = datetime.now(ZoneInfo(settings.familylink_timezone)).date()
    days.setdefault(today.isoformat(), [])
    return {"child": child, "days": [
        {"day": day, "total_seconds": sum(a["seconds"] for a in apps), "apps": apps}
        for day, apps in sorted(days.items()) if day <= today.isoformat()
    ]}


@router.put("/apps")
def put_apps(
    child: str,
    payload: AppLimitsIn,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilyLinkClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    person = _person(child)
    try:
        before = {a["package"]: a for a in _apps(client.get_apps_and_usage(person))}
        for limit in payload.limits:
            # A limit written over a blocked or always allowed app would undo that choice.
            if before.get(limit.package, {}).get("state") not in ("limited", "free"):
                raise HTTPException(
                    status_code=422, detail=f"{limit.package!r} can't be given a limit here",
                    headers={"X-Error-Code": "app_not_limitable"},
                )
        raised = grants.raised_apps(db, child)
        wanted = {}
        for limit in payload.limits:
            extra = raised[limit.package][1] if limit.package in raised else 0
            minutes = None if limit.minutes is None else min(limit.minutes + extra, 1440)
            client.set_app_limit(person, limit.package, minutes)
            grants.keep_after_midnight(db, child, limit.package, limit.minutes)
            wanted[limit.package] = minutes

        for delay in READ_BACK_DELAYS:
            time.sleep(delay)
            after = _apps(client.get_apps_and_usage(person))
            got = {a["package"]: a["minutes"] for a in after}
            if all(got.get(package) == minutes for package, minutes in wanted.items()):
                return _out(db, child, after)
    except FamilyLinkError as exc:
        raise _bad_gateway(exc) from exc
    raise HTTPException(
        status_code=502, detail="Google accepted the app limits but doesn't show them",
        headers={"X-Error-Code": "not_shown"},
    )
