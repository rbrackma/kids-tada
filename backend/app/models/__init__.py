"""SQLAlchemy models — the local completion/coin ledger (ADR-0003).

Google Tasks stays the source of truth for task titles and list ownership;
these tables only ever record what happened locally, so parents can read or
back up the whole state with a plain SQLite client (`sqlite3 data/kids-tasks.db`).
"""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class TaskOccurrence(Base):
    """One completed task, for one child, on one day (ADR-0003).

    A row only exists once the task has been completed — there is no
    "pending" row to create up front, since the pending list always comes
    live from Google Tasks. `id` is the deterministic occurrence key
    `{google_task_id}_{YYYY-MM-DD}` (see app.utils.make_occurrence_id).

    `undone_at` mirrors `CoinBonus.revoked_at`: the row stays (full audit
    trail — who completed it and when is never lost), but once set, this
    occurrence no longer counts as completed (ADR-0014).
    """

    __tablename__ = "task_occurrences"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    google_task_id: Mapped[str] = mapped_column(String, nullable=False)
    occurrence_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    undone_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CoinTransaction(Base):
    """Append-only coin ledger. Balance = SUM(amount) for a child.

    `task_occurrence_id` is unique per child (when set), which is what makes
    coin awards idempotent under retries/double-taps (ADR-0005). Manual
    adjustments (future admin feature) leave it null.
    """

    __tablename__ = "coin_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    task_occurrence_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("task_occurrences.id"), nullable=True
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("child_id", "task_occurrence_id", name="uq_coin_award_per_occurrence"),
    )


class CoinBonus(Base):
    """A manual bonus award an admin grants a child, that the child taps to claim.

    Status is derived from timestamps rather than a separate enum column, so it
    can never drift out of sync: `claimed_at is None and revoked_at is None` is
    pending, `claimed_at is not None and revoked_at is None` is claimed, and any
    `revoked_at` set means revoked — whether that happened before or after the
    child claimed it. Revoking a claimed bonus reverses its CoinTransaction with
    a new negative row (same append-only ledger pattern as everything else);
    revoking a still-pending one just marks it revoked, since no coins were ever
    granted for it.
    """

    __tablename__ = "coin_bonuses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    time_band: Mapped[str] = mapped_column(String, nullable=False)  # "HH:00", 06:00-22:00 (ADR-0016) — opaque to this model
    message: Mapped[str | None] = mapped_column(String, nullable=True)  # optional "why" shown to the child
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class GifCandidate(Base):
    """One Giphy result downloaded for one child, awaiting or past parent review.

    `status` moves pending -> approved|discarded and, from approved, can move
    on to discarded again (a parent re-reviewing an already-kept GIF to free
    disk space) — but never back to pending. The row is never deleted even
    once discarded: `(child_id, giphy_id)` staying in the table forever is
    exactly what stops the daily download job from ever re-fetching an id
    the parent already said no to.
    """

    __tablename__ = "gif_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    giphy_id: Mapped[str] = mapped_column(String, nullable=False)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    keyword: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending", index=True)
    downloaded_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("child_id", "giphy_id", name="uq_gif_per_child"),
    )


class Reward(Base):
    """One item in a child's parent-maintained reward catalog (recompensation).

    `position` fixes display order — the lowest, non-redeemed position is the
    one shown at the top of that child's kiosk screen. A parent can edit
    `title`/`coin_cost` at any time regardless of redemption state, and
    reorders by swapping two rows' `position` (see services/rewards.py), so
    values only need to sort correctly, not stay contiguous.

    Redeeming ("use the coins for this") sets `redeemed_at` and debits a
    CoinTransaction; the row is never deleted or moved out of the list —
    it stays in place, rendered greyed out, so a parent can undo a mistaken
    redemption (clears `redeemed_at`, refunds the coins) and the reward
    reappears exactly where it was. Same reversible-ledger pattern as
    CoinBonus revocation.
    """

    __tablename__ = "rewards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    coin_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ChildSetting(Base):
    """Parent-editable per-child overrides that must survive a container restart.

    .env is bind-mounted read-only into the backend container (see compose.yml),
    so nothing at runtime can persist a change back to CHILD_N_GIPHY_KEYWORDS —
    this table is the alternative: it lives in the same `kids-data` volume as
    the rest of the DB, so an override written here survives a restart or
    redeploy. A missing row means "no override — use the .env value" (see
    app/services/child_settings.py).
    """

    __tablename__ = "child_settings"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    giphy_keywords: Mapped[str] = mapped_column(String, nullable=False)  # space-separated, mirrors CHILD_N_GIPHY_KEYWORDS
