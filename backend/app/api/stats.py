"""Admin's 📊 Stats (ADR-0064, step 2): read-only figures over time, and the same as CSV."""
from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import stats as stats_service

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
