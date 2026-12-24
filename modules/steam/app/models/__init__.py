"""SQLAlchemy models for the Steam provider module (ADR-0048).

Steam stays the source of truth for each child's limits; this module only
remembers what it granted, so a retry never grants twice and a parent can
see what was changed and when.
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Grant(Base):
    """One screen-time reward granted in Steam.

    `reward_id` is the kiosk backend's own `ScreenTimeReward` id and the
    primary key, so a retry of the same reward is a no-op, not a second grant.

    A grant writes Steam's one-day override (`temporary_playtime_restrictions`):
    today's limit becomes `base_minutes + minutes` until `expires_at` (the next
    local midnight), and Steam drops it on its own -- there is nothing to
    restore. `base_minutes` is the limit that applied just before, including
    an earlier reward's override, which is how two rewards on one day add up.

    `base_minutes` None means the child had no daily-minutes limit today, so
    there was nothing to raise: the grant is recorded (the reward is honoured)
    but Steam was not written to (`new_minutes` is None too).

    With the `weekly` method (raise today's weekly cap instead), Steam does not
    expire anything: `day_index`, `original_minutes` and `restore_at` say what to
    put back at midnight, and `restored_at` is set once that's done -- the same
    crash-safe pattern as Family Link's app limits.
    """

    __tablename__ = "grants"

    reward_id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    steamid: Mapped[str] = mapped_column(String, nullable=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    base_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    new_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # UTC, naive (SQLite stores no time zone).
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # temporary / weekly -- how it was written (ADR-0048).
    method: Mapped[str | None] = mapped_column(String, nullable=True)

    # "weekly" only (see the class docstring).
    day_index: Mapped[int | None] = mapped_column(Integer, nullable=True)  # Sunday = 0
    original_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    restore_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # UTC, naive
    restored_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    granted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class DailyBaseline(Base):
    """A child's total Steam playtime (seconds, all games) the first time the module saw
    it on a given local day -- "played today" is the current total minus this. Steam has
    no per-day figure, so this is an estimate: if the module first looks mid-day, play
    before that moment isn't counted."""

    __tablename__ = "daily_baselines"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[str] = mapped_column(String, primary_key=True)  # local date, YYYY-MM-DD
    total_seconds: Mapped[int] = mapped_column(Integer, nullable=False)


class GameBaseline(Base):
    """The same per game, for the time each game was played (ADR-0088). A game with no row on a day
    that has others was first played that day. Kept two weeks: the backend has copied the rest."""

    __tablename__ = "game_baselines"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[str] = mapped_column(String, primary_key=True)  # local date, YYYY-MM-DD
    appid: Mapped[int] = mapped_column(Integer, primary_key=True)
    total_seconds: Mapped[int] = mapped_column(Integer, nullable=False)


class GameName(Base):
    """A game's name, from Steam's public shop page, asked once."""

    __tablename__ = "game_names"

    appid: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)


class ChildLink(Base):
    """Which Steam account is which kiosk child's, chosen in Admin (ADR-0078).

    A child a parent has unlinked keeps a row with no `external_id`, so an old line in .env
    can't link them again at the next start.
    """

    __tablename__ = "child_links"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    external_id: Mapped[str | None] = mapped_column(String, nullable=True)
