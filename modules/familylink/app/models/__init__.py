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


class CookieSession(Base):
    """One pasted Google session, from paste to death (ADR-0052, "How long a session lives").

    Kept so the question "why does the cookie keep dying?" has an answer: how long each one
    lasted, how many refreshes Google accepted, and what happened just before the end.
    Cookie *names* only, never values."""

    __tablename__ = "cookie_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)  # UTC, naive
    # "paste" (POST /admin/cookie), "env" (FAMILYLINK_INITIAL_COOKIE, before ADR-0071) or "found" (a cookie
    # file already there when the module started, e.g. from before this journal existed).
    source: Mapped[str] = mapped_column(String, nullable=False)
    cookie_names: Mapped[str] = mapped_column(String, nullable=False, default="")  # comma-separated
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # "check-failed" (Google stopped accepting it), "rotation-refused", "replaced" (a new paste).
    end_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    rotated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Refreshes that renewed __Secure-1PSIDTS / 3PSIDTS, the cookie that keeps the session
    # alive. Google answering with only SIDCC cookies doesn't count: the session still ends
    # when its PSIDTS runs out (seen on the NAS, December 2026: ~2 h, PSIDTS never renewed).
    psidts_renewed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unchanged: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    refused: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CookieEvent(Base):
    """What happened to a session, in order: checks, refreshes and their outcome (names of
    the cookies Google renewed, never values). Kept 90 days."""

    __tablename__ = "cookie_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    # pasted | check-ok | check-failed | check-error | rotated | unchanged | refused | rotate-failed
    kind: Mapped[str] = mapped_column(String, nullable=False)
    detail: Mapped[str] = mapped_column(String, nullable=False, default="")


class ChildLink(Base):
    """Which Family Link account is which kiosk child's, chosen in Admin (ADR-0078).

    A child a parent has unlinked keeps a row with no `external_id`, so an old line in .env
    can't link them again at the next start.
    """

    __tablename__ = "child_links"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    external_id: Mapped[str | None] = mapped_column(String, nullable=True)
    # JSON, {name: id}: the names given in .env to devices and apps before Admin offered lists.
    devices: Mapped[str] = mapped_column(String, nullable=False, default="{}")
    apps: Mapped[str] = mapped_column(String, nullable=False, default="{}")
