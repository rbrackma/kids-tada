"""The provider contract (ADR-0046 step 3): POST /grant {child, device, app?,
minutes, reward_id}. /health lives on the app itself (app/main.py), matching
the Pronote module's layout.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client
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


class GrantResponse(BaseModel):
    reward_id: str
    granted: bool  # always true on 200 -- false is never returned, a failure is an HTTP error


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
        )
    except FamilyLinkAuthError as exc:
        raise HTTPException(status_code=502, detail=f"Family Link sign-in expired: {exc}") from exc
    except (UnknownChildError, UnknownDeviceError, UnknownAppError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FamilyLinkError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return GrantResponse(reward_id=payload.reward_id, granted=True)
