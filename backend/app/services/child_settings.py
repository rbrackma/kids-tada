"""Parent-editable child settings that must survive a container restart.

.env is bind-mounted read-only into the backend container (see compose.yml),
so CHILD_N_GIPHY_KEYWORDS can never be written back to it at runtime. This
module lets the Admin app override a child's Giphy keywords instead,
persisting the override in the `child_settings` table (app/models.py) — which
lives in the same `kids-tada-backend-data` volume as the rest of the DB, so it survives a
restart or redeploy. A missing row means "no override — use the .env value".
"""
from sqlalchemy.orm import Session

from app.core.config import ChildConfig
from app.models import ChildSetting


def get_giphy_keywords_override(db: Session, child_id: str) -> list[str] | None:
    row = db.get(ChildSetting, child_id)
    return row.giphy_keywords.split() if row is not None else None


def set_giphy_keywords_override(db: Session, child_id: str, keywords: list[str]) -> list[str]:
    cleaned = [k.strip() for k in keywords if k.strip()]
    row = db.get(ChildSetting, child_id)
    if row is None:
        row = ChildSetting(child_id=child_id, giphy_keywords="")
        db.add(row)
    row.giphy_keywords = " ".join(cleaned)
    db.commit()
    return cleaned


def clear_giphy_keywords_override(db: Session, child_id: str) -> None:
    row = db.get(ChildSetting, child_id)
    if row is not None:
        db.delete(row)
        db.commit()


def effective_giphy_keywords(db: Session, child: ChildConfig) -> list[str]:
    """The keywords actually used for `child` — the DB override when a parent
    has set one from the Admin app, else the CHILD_N_GIPHY_KEYWORDS default."""
    override = get_giphy_keywords_override(db, child.id)
    return child.giphy_keywords if override is None else override
