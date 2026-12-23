"""SQLAlchemy models for the Family Safety provider module (ADR-0066).

Microsoft stays the source of truth for each child's limits; this module only
remembers what it granted and which days it raised, so a retry never grants
twice and a raised day is always put back.
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Grant(Base):
    """One screen-time reward granted in Family Safety.

    `reward_id` is the kiosk backend's own `ScreenTimeReward` id and the primary
    key, so a retry of the same reward is a no-op, not a second grant.

    `method` says how it was written: `daily` (today's limit raised from
    `base_minutes` to `new_minutes`), `window` (Windows unlocked until
    `expires_at`), or `none` (no limit today: the reward is honoured, nothing was
    written).
    """

    __tablename__ = "grants"

    reward_id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    method: Mapped[str] = mapped_column(String, nullable=False)
    base_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    new_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # UTC, naive
    granted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class RaisedDay(Base):
    """A day whose limit this module raised and must put back after midnight.

    Family Safety has no one-day limit: "today" is an entry of the weekly schedule,
    so without this next week's same day would keep the extra minutes. The row is
    saved *before* Microsoft is asked, so a crash between the two never loses the
    original.

    `written` lists every value the module wrote or tried to write that day (comma
    separated). The day is only put back if it still shows one of them: anything
    else is a parent's own change, which wins.
    """

    __tablename__ = "raised_days"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[str] = mapped_column(String, primary_key=True)  # local date, YYYY-MM-DD
    original_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    written: Mapped[str] = mapped_column(String, nullable=False, default="")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # put back, or left to the parent

    def written_values(self) -> set[int]:
        return {int(v) for v in self.written.split(",") if v}

    def add_written(self, minutes: int) -> None:
        self.written = ",".join(str(v) for v in sorted(self.written_values() | {minutes}))


class ChildLink(Base):
    """Which Family Safety account is which kiosk child's, chosen in Admin (ADR-0078).

    A child a parent has unlinked keeps a row with no `external_id`, so an old line in .env
    can't link them again at the next start.
    """

    __tablename__ = "child_links"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    external_id: Mapped[str | None] = mapped_column(String, nullable=True)
