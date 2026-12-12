"""SQLAlchemy models for the Family Link provider module (ADR-0046 step 3).

Family Link itself stays the source of truth for the child's actual
restrictions; this module only remembers what *it* changed and needs to put
back, and what it has already granted so a retry never grants twice.
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Grant(Base):
    """One screen-time reward granted in Family Link.

    `reward_id` is the kiosk backend's own `ScreenTimeReward` id and is the
    primary key, so a retry of the same reward is a no-op rather than a
    second grant (ADR-0046: "Each grant is keyed on reward_id").

    Two kinds, told apart by whether `app_package` is set:

    - **App reward** (`app_package` set): raises that app's daily limit by
      `minutes` via `apps:updateRestrictions` (confirmed working in the
      step-2 spike). `original_limit_minutes` is what the app's limit was
      *before* the grant -- `None` means it had no limit at all, which is
      itself a value to restore to, not a missing one. `restore_at` is
      midnight; `restored_at` is set once the restore has actually run, so a
      crash between grant and restore is recoverable on start-up (the ADR's
      "a reboot never leaves an app unlimited").
    - **Device reward** (`app_package` is `None`, `device_id` is set):
      grants `minutes` of Family Link's own bonus time on that device
      instead (confirmed device-wide, not per-app, in the same spike).
      Family Link expires bonus time on its own, so `original_limit_minutes`
      and the restore fields stay unused for this kind.
    """

    __tablename__ = "grants"

    reward_id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)

    # Exactly one of these identifies what the grant acted on.
    app_package: Mapped[str | None] = mapped_column(String, nullable=True)
    device_id: Mapped[str | None] = mapped_column(String, nullable=True)

    minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    # App rewards only (see class docstring); unused for a device reward.
    original_limit_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    restore_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    restored_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    granted_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class ScheduleSnapshot(Base):
    """The last weekly schedule read from (or written to) Family Link for a child, so
    Admin can still show it when Google can't be reached -- an expired cookie included.
    One row per child, replaced on every successful sync."""

    __tablename__ = "schedule_snapshots"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    data: Mapped[str] = mapped_column(String, nullable=False)  # JSON, parse_time_limits' shape
    synced_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)  # UTC, naive
