"""The provider contract (ADR-0046 step 3, reused as-is by ADR-0048):
POST /grant {reward_id, child, minutes, device?, app?}. `device` and `app` are
the rule's labels ("Compte", "Jeu") -- shown on the kiosk card, not needed
here, because Steam's limit is account-wide. Plus GET /people/{child}/playtime,
to see today's effective limit while setting up.
"""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_reader, read_pin
from app.core.config import settings
from app.db.session import get_db
from app.services import grants
from app.services.grants import NotPlayableToday, UnknownChildError
from app.services.steam_client import SteamAuthError, SteamClient, SteamError, today_limit

router = APIRouter(tags=["grant"])


class GrantRequest(BaseModel):
    reward_id: str
    child: str
    minutes: int
    # Sent by the backend for every provider; labels only for Steam.
    device: str | None = None
    app: str | None = None
    # A parent's decision to grant anyway on a day with no allowed hours: opens today's
    # hours too, in Steam's one-day override (dropped at midnight).
    allow_outside_hours: bool = False


class GrantResponse(BaseModel):
    reward_id: str
    granted: bool  # always true on 200 -- a failure is an HTTP error
    base_minutes: int | None  # None: no limit today, nothing was raised
    new_minutes: int | None


class PlaytimeResponse(BaseModel):
    child: str
    steamid: str
    limited_today: bool
    minutes_today: int | None
    temporary_override: bool


def _steam_http_error(exc: SteamError) -> HTTPException:
    if isinstance(exc, SteamAuthError):
        return HTTPException(status_code=502, detail=f"Steam sign-in expired: {exc}", headers={"X-Error-Code": "signed_out"})
    return HTTPException(status_code=502, detail=str(exc))


@router.post("/grant", response_model=GrantResponse)
def grant(
    payload: GrantRequest,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: SteamClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> GrantResponse:
    if payload.minutes < 1:
        raise HTTPException(status_code=422, detail="minutes must be at least 1")
    try:
        result = grants.grant_reward(
            db, client, reward_id=payload.reward_id, child_id=payload.child,
            minutes=payload.minutes, pin=read_pin(), allow_outside_hours=payload.allow_outside_hours,
        )
    except NotPlayableToday as exc:
        # 409 + a stable code: the backend puts the reward on hold for a parent to decide.
        raise HTTPException(status_code=409, detail={"code": "not_playable_today", "message": str(exc)}) from exc
    except UnknownChildError as exc:
        raise HTTPException(status_code=422, detail=str(exc), headers={"X-Error-Code": "not_linked"}) from exc
    except SteamError as exc:
        raise _steam_http_error(exc) from exc
    return GrantResponse(
        reward_id=payload.reward_id, granted=True,
        base_minutes=result.base_minutes, new_minutes=result.new_minutes,
    )


@router.get("/people/{child}/playtime", response_model=PlaytimeResponse)
def playtime(
    child: str,
    client: SteamClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> PlaytimeResponse:
    cfg = settings.child(child)
    if cfg is None:
        raise HTTPException(
            status_code=422, detail=f"Kiosk child {child!r} is not linked to a Steam account (Admin)",
            headers={"X-Error-Code": "not_linked"},
        )
    try:
        data = client.get_playtime(cfg.steamid)
    except SteamError as exc:
        raise _steam_http_error(exc) from exc
    limit = today_limit(data, datetime.now(UTC).astimezone(ZoneInfo(settings.steam_timezone)))
    return PlaytimeResponse(
        child=child, steamid=cfg.steamid, limited_today=limit.minutes is not None,
        minutes_today=limit.minutes, temporary_override=limit.temporary,
    )
