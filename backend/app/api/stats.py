"""Admin's 📊 Stats (ADR-0064): read-only figures over time, the same as CSV (step 2), what
is feasible at each child's recent pace (step 4), and a child's year in review (step 5)."""
from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import feasible as feasible_service
from app.services import stats as stats_service
from app.services import year_review as year_review_service

router = APIRouter(tags=["stats"])


def _load(db: Session, who: str, period: str, day: date | None) -> dict:
    try:
        return stats_service.stats(db, who, period, day)
    except LookupError:
        raise HTTPException(status_code=404, detail="Unknown child") from None
    except ValueError:
        raise HTTPException(status_code=422, detail=f"period must be one of {', '.join(stats_service.PERIODS)}") from None


@router.get("/stats")
def get_stats(
    who: str = Query("family", description="A child's id, or `family`"),
    period: str = Query("month", description="week, month, school_year or year"),
    day: date | None = Query(None, alias="date", description="Any day inside the period; today by default"),  # noqa: B008 - FastAPI idiom
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    return _load(db, who, period, day)


@router.get("/stats/feasible")
def get_feasible(
    who: str = Query("family", description="A child's id, or `family`"),
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """How long each reward not bought yet takes at the last 8 weeks' pace, holidays left out.

    Apart from /stats because it asks the school module for the timetable: a slow school site
    must not hold up the other figures.
    """
    try:
        return feasible_service.feasible(db, who)
    except LookupError:
        raise HTTPException(status_code=404, detail="Unknown child") from None


@router.get("/stats/year-review")
def get_year_review(
    who: str = Query(description="A child's id"),
    period: str = Query("year", description="year or school_year"),
    day: date | None = Query(None, alias="date", description="Any day inside the year; by default this year, or in January the last one"),  # noqa: B008 - FastAPI idiom
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> dict:
    """One child's year as a story: only what went well (no coins lost, no penalties)."""
    try:
        return year_review_service.year_review(db, who, period, day)
    except LookupError:
        raise HTTPException(status_code=404, detail="Unknown child") from None
    except ValueError:
        raise HTTPException(status_code=422, detail="period must be year or school_year") from None


def _cell(value) -> str:
    """A spreadsheet must never run a reward title as a formula."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") and not text.lstrip("-").replace(".", "", 1).isdigit() else text


@router.get("/stats.csv")
def get_stats_csv(
    who: str = Query("family"),
    period: str = Query("month"),
    day: date | None = Query(None, alias="date"),  # noqa: B008 - FastAPI idiom
    db: Session = Depends(get_db),  # noqa: B008 - FastAPI DI idiom
) -> Response:
    data = _load(db, who, period, day)
    out = io.StringIO()
    writer = csv.writer(out)
    for row in stats_service.csv_rows(data):
        writer.writerow([_cell(v) for v in row])
    start = data["current"]["period"]["start"]
    return Response(
        content="\ufeff" + out.getvalue(),  # BOM: Excel then reads accents right
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="kids-tada-stats-{who}-{period}-{start}.csv"'},
    )
