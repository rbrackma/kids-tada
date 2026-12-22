"""What to look for on Giphy, per child: typed by a parent in Admin, in the `child_settings` table.

A missing row means nobody chose yet: DEFAULT_GIPHY_KEYWORDS applies. A row with no word means no
GIF for this child.
"""
from sqlalchemy.orm import Session

from app.core.config import ChildConfig
from app.models import ChildSetting

# One search for the two words together.
DEFAULT_GIPHY_KEYWORDS = ["cute cats"]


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
    override = get_giphy_keywords_override(db, child.id)
    return DEFAULT_GIPHY_KEYWORDS if override is None else override
