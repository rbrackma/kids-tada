"""The provider contract (ADR-0046 step 3): POST /grant {child, device, app?,
minutes, reward_id}, and GET /people/{child}/catalog so Admin can offer a
dropdown of this child's real devices/apps instead of a hand-typed label.
/health lives on the app itself (app/main.py), matching the Pronote
module's layout.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_reader
from app.core.config import settings
from app.db.session import get_db
from app.services import grants
from app.services.familylink_client import FamilyLinkAuthError, FamilyLinkClient, FamilyLinkError
from app.services.grants import UnknownAppError, UnknownChildError, UnknownDeviceError

router = APIRouter(tags=["grant"])


class GrantRequest(BaseModel):
    reward_id: str
    child: str
    device: str
    app: str | None = None
    minutes: int
    # Bypass the names kept with the child's link when the caller already
    # has the real id -- the catalog dropdown's whole point. device/app above
    # stay required/sent regardless, for display and for a caller that only
    # ever has the label (unchanged, pre-dropdown behaviour).
    device_id: str | None = None
    app_package: str | None = None


class GrantResponse(BaseModel):
    reward_id: str
    granted: bool  # always true on 200 -- false is never returned, a failure is an HTTP error


class CatalogDevice(BaseModel):
    id: str
    label: str


class CatalogApp(BaseModel):
    package: str
    label: str


class CatalogResponse(BaseModel):
    devices: list[CatalogDevice]
    apps: list[CatalogApp]


@router.post("/grant", response_model=GrantResponse)
def grant(
    payload: GrantRequest,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilyLinkClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> GrantResponse:
    try:
        grants.grant_reward(
            db, client,
            reward_id=payload.reward_id,
            child_id=payload.child,
            minutes=payload.minutes,
            device_label=payload.device,
            app_label=payload.app,
            device_id=payload.device_id,
            app_package=payload.app_package,
        )
    except FamilyLinkAuthError as exc:
        raise HTTPException(status_code=502, detail=f"Family Link sign-in expired: {exc}", headers={"X-Error-Code": "signed_out"}) from exc
    except UnknownChildError as exc:
        raise HTTPException(status_code=422, detail=str(exc), headers={"X-Error-Code": "not_linked"}) from exc
    except (UnknownDeviceError, UnknownAppError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FamilyLinkError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return GrantResponse(reward_id=payload.reward_id, granted=True)


@router.get("/people/{child}/catalog", response_model=CatalogResponse)
def catalog(
    child: str,
    client: FamilyLinkClient = Depends(get_reader),  # noqa: B008 - FastAPI DI idiom
) -> CatalogResponse:
    cfg = settings.child(child)
    if cfg is None:
        raise HTTPException(
            status_code=422, detail=f"Kiosk child {child!r} is not linked to a Family Link account (Admin)"
        )
    try:
        data = client.get_catalog(cfg.person_id)
    except FamilyLinkAuthError as exc:
        raise HTTPException(status_code=502, detail=f"Family Link sign-in expired: {exc}", headers={"X-Error-Code": "signed_out"}) from exc
    except FamilyLinkError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return CatalogResponse(**data)
