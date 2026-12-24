"""The year in review on the kiosk (ADR-0064): Admin's switch, and what each child's column shows."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import year_review

router = APIRouter(tags=["year-review-card"])


class YearReviewCard(BaseModel):
    enabled: bool


@router.get("/admin/year-review-card", response_model=YearReviewCard)
def read_card_setting(db: Session = Depends(get_db)) -> YearReviewCard:  # noqa: B008 - FastAPI DI idiom
    return YearReviewCard(enabled=year_review.card_enabled(db))


@router.put("/admin/year-review-card", response_model=YearReviewCard)
def write_card_setting(body: YearReviewCard, db: Session = Depends(get_db)) -> YearReviewCard:  # noqa: B008 - FastAPI DI idiom
    year_review.set_card_enabled(db, body.enabled)
    return body


@router.get("/kiosk/children/{child_id}/year-review")
def kiosk_year_review(child_id: str, db: Session = Depends(get_db)) -> dict:  # noqa: B008 - FastAPI DI idiom
    """{card: null} when it is switched off, out of season, or the year is still empty."""
    try:
        return {"card": year_review.kiosk_card(db, child_id)}
    except LookupError:
        raise HTTPException(status_code=404, detail="Unknown child") from None
