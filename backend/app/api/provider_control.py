"""Guards every route that changes something in Family Link, Steam or Family Safety (ADR-0070):
once a parent has handed a system back to its own app, Kids-TaDa refuses to write there, whichever
button, old tab or script asks. Reading stays allowed.
"""
from collections.abc import Callable

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.error_codes import coded
from app.db.session import get_db
from app.services import screen_time


def writes_allowed(provider_id: str) -> Callable[..., None]:
    def check(db: Session = Depends(get_db)) -> None:  # noqa: B008 - FastAPI DI idiom
        if not screen_time.is_managed(db, provider_id):
            label = screen_time.INCENTIVE_PROVIDERS[provider_id].label
            raise HTTPException(
                status_code=409, detail=f"{label} is managed in its own app, not in Kids-TaDa",
                headers=coded("managed_elsewhere"),
            )

    return check
