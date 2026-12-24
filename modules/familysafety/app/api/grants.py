"""The provider contract (ADR-0046 step 3, reused as-is by ADR-0066):
POST /grant {reward_id, child, minutes, device?, app?}. `device` and `app` are the
rule's labels, shown on the kiosk card; the limit covers all the child's PCs.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client
from app.api.playtime import bad_gateway
from app.db.session import get_db
from app.services import grants
from app.services.familysafety_client import FamilySafetyClient, FamilySafetyError

router = APIRouter(tags=["grant"])


class GrantRequest(BaseModel):
    reward_id: str
    child: str
    minutes: int
    device: str | None = None
    app: str | None = None
    # A parent's decision to grant although Windows is locked or today's hours are over.
    allow_outside_hours: bool = False


class GrantResponse(BaseModel):
    reward_id: str
    granted: bool  # always true on 200 -- a failure is an HTTP error
    method: str  # daily | window | none (no limit today, nothing was written)
    base_minutes: int | None
    new_minutes: int | None


@router.post("/grant", response_model=GrantResponse)
def grant(
    payload: GrantRequest,
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
    client: FamilySafetyClient = Depends(get_client),  # noqa: B008 - FastAPI DI idiom
) -> GrantResponse:
    if payload.minutes < 1:
        raise HTTPException(status_code=422, detail="minutes must be at least 1")
    try:
        result = grants.grant_reward(
            db, client, reward_id=payload.reward_id, child_id=payload.child,
            minutes=payload.minutes, allow_outside_hours=payload.allow_outside_hours,
        )
    except grants.NeedsParent as exc:
        # 409 + a stable code: the backend puts the reward on hold for a parent to decide.
        raise HTTPException(status_code=409, detail={"code": exc.code, "message": str(exc)}) from exc
    except grants.UnknownChildError as exc:
        raise HTTPException(status_code=422, detail=str(exc), headers={"X-Error-Code": "not_linked"}) from exc
    except FamilySafetyError as exc:
        raise bad_gateway(exc) from exc
    return GrantResponse(
        reward_id=payload.reward_id, granted=True, method=result.method,
        base_minutes=result.base_minutes, new_minutes=result.new_minutes,
    )
