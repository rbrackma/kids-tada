"""SQLAlchemy models — the local completion/coin ledger (ADR-0003).

Google Tasks stays the source of truth for task titles and list ownership;
these tables only ever record what happened locally, so parents can read or
back up the whole state with a plain SQLite client (`sqlite3 data/kids-tasks.db`).
"""
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.secret_store import EncryptedString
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
    CoinTransaction; the row keeps its `position`, so a parent can undo a
    mistaken redemption (clears `redeemed_at`, refunds the coins) and the
    reward reappears exactly where it was. Used before today, it is history
    (ADR-0053), which a parent can delete: the coins and the stats have
    their own rows (CoinTransaction, RewardPurchase).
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


class Countdown(Base):
    """A parent-started pressure timer ("stop the tablet in 5 minutes or lose
    coins") — deliberately modeled after CoinBonus/Reward's timestamp-derived
    status rather than a status enum, for the same reason: it can never drift
    out of sync, and every state transition is naturally its own audit trail.

    Targets either one child (`child_id` set, `pool=False`) or the whole
    coin-pool at once (`pool=True`, `child_id` ignored) — see ADR-0013 for what
    "the pool" means. `duration_seconds` is the main phase the parent chose;
    a fixed `GRACE_SECONDS` (services/countdowns.py) is always appended after
    it before the countdown counts as expired, so the child watching it never
    sees the exact bald number the parent typed as the true deadline.

    Resolution is one of three mutually exclusive timestamps, first one set
    wins and no other can be set afterwards (enforced in the service layer,
    not the DB): `acknowledged_at` (child tapped in time — no penalty),
    `penalty_applied_at` (coins were actually deducted — either because time
    ran out with no tap, or because a parent forced it with `/enforce`, which
    can also fire *after* a tap, overriding it — see the API), or
    `cancelled_at` (a parent aborted it outright, e.g. started by mistake —
    no penalty, not even a record of what would have happened).
    """

    __tablename__ = "countdowns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    child_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    pool: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    label: Mapped[str] = mapped_column(String, nullable=False)  # what the child must do, e.g. "Arrête la tablette"
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    penalty_coins: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    penalty_applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    penalty_source: Mapped[str | None] = mapped_column(String, nullable=True)  # "timeout" | "enforced"
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # legacy: no longer set — several countdowns can now run side by side
    # Superhero flows (ADR-0047). mode: "stop" (Super stop — answer "did you
    # really stop?" once time is up) or "listen" (Super j'écoute — tick the
    # chosen tasks before time is up); None = a pre-ADR-0047 classic countdown.
    mode: Mapped[str | None] = mapped_column(String, nullable=True)
    source: Mapped[str | None] = mapped_column(String, nullable=True)  # "kiosk" | "admin"
    # JSON: [{"child_id", "task_id" (occurrence id), "summary"}] — listen mode only
    listen_tasks: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON: [{"label", "done"}] — free-text tasks a parent added, ticked on the kiosk
    extra_tasks: Mapped[str | None] = mapped_column(Text, nullable=True)
    # What the penalty actually cost once applied (2x penalty_coins for a cheat)
    applied_penalty_coins: Mapped[int | None] = mapped_column(Integer, nullable=True)


class SuperStopOption(Base):
    """One admin-curated "thing to stop" for a child (ADR-0047) — the kiosk's
    Super stop picker offers these as one-tap choices, so starting a flow stays
    click-only; a free-text entry is still possible there for anything missing.
    """

    __tablename__ = "super_stop_options"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    child_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class SuperHeroDisabledChild(Base):
    """A child the parent has taken off the kiosk's « Appeler un super-héros »
    picker (ADR-0047). A row means "not offered on the kiosk"; no row means
    offered — so every child is available by default and adding a child to
    .env needs no extra step. A parent can still start a Super stop for them
    from the Admin page.
    """

    __tablename__ = "super_hero_disabled_children"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)


class SuperHeroImageChoice(Base):
    """Which picture a child's Super stop / Super j'écoute shows on the kiosk
    (ADR-0047 addendum). One row per (child, mode); no row = the mode's default
    image. `image` is an id from services/countdowns.py SUPER_HERO_IMAGES, or
    "none" for a text-only banner.
    """

    __tablename__ = "super_hero_image_choices"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    mode: Mapped[str] = mapped_column(String, primary_key=True)
    image: Mapped[str] = mapped_column(String, nullable=False)


class ChildSetting(Base):
    """What to look for on Giphy for this child, typed in Admin. A missing row means the default,
    "cute cats" (see app/services/child_settings.py).
    """

    __tablename__ = "child_settings"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    giphy_keywords: Mapped[str] = mapped_column(String, nullable=False)  # space-separated


class HomeworkCompletion(Base):
    """One homework item this child has ticked off on the kiosk (ADR-0023).

    Homework itself lives in the provider module, never here — this table is
    only the local record of "our child ticked it", which is what makes the
    coin award idempotent under a double-tap or a retry: the insert either
    succeeds once or raises, exactly like `task_occurrences` does for chores
    (ADR-0005).

    It is deliberately a *new* table rather than a column on
    `coin_transactions`: the schema is created with `create_all`, which adds
    new tables to an existing database but never new columns to an existing
    one, so a column here would simply not appear on an already-deployed NAS.
    """

    __tablename__ = "homework_completions"

    # The provider's own stable homework id (contract-level, not Pronote's).
    id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    # Copied at completion time so the coin history stays readable even after
    # the item ages out of the provider's sync window.
    subject: Mapped[str] = mapped_column(String, nullable=False, default="")
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # Coins granted by the *most recent* completion of this item — this is the
    # amount an undo reverses. Zero once the re-award cap is reached.
    coins_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # True when this was completed ahead of the always-visible horizon, i.e.
    # it earned the work-ahead bonus. Kept for the admin/coin audit trail.
    ahead_of_horizon: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    # Set when a mistaken tick is reversed — by a parent in Admin, or
    # automatically after the same item is un-ticked upstream (ADR-0024). The
    # row is never deleted, matching TaskOccurrence.undone_at (ADR-0014): the
    # coin reversal is a new negative ledger row, so history stays intact.
    undone_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # How many times this item has paid out. A misfired tick should not cost a
    # child the coins for actually doing the work, but an undo/redo loop must
    # not be farmable either — see MAX_AWARDS_PER_ITEM in services/homework.py.
    times_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class GradeAcknowledgement(Base):
    """One grade this child has acknowledged on the kiosk (ADR-0028).

    Grades live in the provider module, never here — this is only the local
    record of "our child saw it and tapped it", which is what makes the coin
    award idempotent under a double-tap (same PK-collision idempotency as
    `HomeworkCompletion`/`task_occurrences`) and also what keeps an
    acknowledged grade from reappearing after it ages out of the module's own
    synced set.

    Unlike homework there is no upstream push (a grade is not a checkbox) and
    no undo — a mistaken tap is corrected with the existing manual
    coin-adjustment tool in Admin instead, so this table stays a plain,
    append-only record with none of `HomeworkCompletion`'s undo columns.
    """

    __tablename__ = "grade_acknowledgements"

    # The provider's own stable grade id (contract-level, not Pronote's).
    id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    # Copied at acknowledgement time so the coin history stays readable even
    # after the grade ages out of the provider's synced set.
    subject: Mapped[str] = mapped_column(String, nullable=False, default="")
    grade_value: Mapped[float] = mapped_column(Float, nullable=False)
    out_of: Mapped[float] = mapped_column(Float, nullable=False)
    coins_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    acknowledged_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class DocumentFilingAward(Base):
    """One scanned document a child has been paid a coin for filing (ADR-0041).

    The document itself lives in the classify module, never here — this is only the record
    that its coin was paid, which is what keeps it from being paid twice: the same
    PK-collision idempotency as `GradeAcknowledgement`. A scan put back in the folder under
    the same name is the same document id, so it cannot be turned into a second coin either.

    Written only when a coin was actually paid. A delete, a non-course folder and anything
    done in Admin leave no row here — and no coin.
    """

    __tablename__ = "document_filing_awards"

    # The classify module's own document id (a hash of the file name).
    id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    # The folder it was filed under, copied so the coin history stays readable.
    folder: Mapped[str] = mapped_column(String, nullable=False, default="")
    coins_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    awarded_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class RewardUnitSettings(Base):
    """The one household-wide choice of reward-unit icon shown throughout the
    kiosk and Admin — coin, star, or heart. Purely cosmetic: the underlying
    ledger and every other coin/text label stay unchanged, only the glyph
    rendered next to a balance or cost differs. A single row, same pattern as
    GradeSettings above.
    """

    __tablename__ = "reward_unit_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    unit: Mapped[str] = mapped_column(String, nullable=False, default="coin")


class ConfirmDelaySettings(Base):
    """Strict mode as it was for the whole household, before each child had their own (ChildConfirmDelay).
    Never written any more: what a child nobody chose for yet still has. One row; none means off."""

    __tablename__ = "confirm_delay_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)


class ChildConfirmDelay(Base):
    """Strict mode (ADR-0010): how many seconds before a task this child tapped can be confirmed on the
    kiosk."""

    __tablename__ = "child_confirm_delays"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)


class YearReviewCardSettings(Base):
    """Whether the kiosk shows each child their year around New Year (ADR-0064). One row; none means off."""

    __tablename__ = "year_review_card_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class LanguageSettings(Base):
    """The one household-wide interface language (ADR-0051): fr, en or de.
    The kiosk and Admin read it from GET /config. Household data (task titles,
    homework, names) is never translated. A single row, same pattern as
    RewardUnitSettings above.
    """

    __tablename__ = "language_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    language: Mapped[str] = mapped_column(String, nullable=False, default="fr")


class GradeSettings(Base):
    """The one household-wide grade-display policy (ADR-0028): the grading
    scale (e.g. France's 0-20) and the range within it that is "good enough"
    to show a child at all and to pay a coin for — one slider serving both
    purposes, per how the feature was asked for. A single row, not per child:
    confirmed as the simpler, sufficient scope for this household.

    `scale_max` is the best grade and `scale_worst` the worst (0 when unset, ADR-0067). In
    Germany the best one is the smaller number: worst 6, best 1. The two thresholds are plain
    numbers on that scale, the smaller one first whichever way the scale runs.
    """

    __tablename__ = "grade_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    scale_max: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    scale_worst: Mapped[float | None] = mapped_column(Float, nullable=True)
    coin_threshold_min: Mapped[float] = mapped_column(Float, nullable=False, default=16.0)
    coin_threshold_max: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)


class ScreenTimeRule(Base):
    """A parent's rule: when every task of one Google Tasks list is done today, the child
    earns screen time (ADR-0046, step 1).

    The "group" is exactly one Google Tasks list — the same thing the kiosk draws as one
    section, on the weekdays its DAYCODE title says (ADR-0019), with its tasks at the
    times their own titles give (ADR-0009). It is keyed by the list's own id, which
    survives a rename; `task_list_label` is only a copy for display.

    `provider` is the system the time is granted in — `family_link` today, others (Steam)
    later; see `INCENTIVE_PROVIDERS` in `app/services/screen_time.py`. `device` and `app`
    are free text a parent reads in the "to grant" list (step 1 connects to no provider,
    so nothing machine-readable is needed yet): for Family Link, the device and the app;
    for a future provider, whatever its own two labels say (e.g. account and game). `app`
    empty means the whole device.
    """

    __tablename__ = "screen_time_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    provider: Mapped[str] = mapped_column(
        String, nullable=False, default="family_link", server_default="family_link"
    )
    task_list_id: Mapped[str] = mapped_column(String, nullable=False)
    task_list_label: Mapped[str] = mapped_column(String, nullable=False, default="")
    # Any lists beyond the one above (ADR-0046 follow-up) -- the reward requires every
    # task of every targeted list, not just this one. Empty/absent means a single-list
    # rule, exactly as before this existed. JSON [{"id": ..., "label": ...}, ...].
    extra_task_lists: Mapped[str | None] = mapped_column(String, nullable=True)
    device: Mapped[str] = mapped_column(String, nullable=False)
    app: Mapped[str | None] = mapped_column(String, nullable=True)
    # The real Family Link id picked from the live catalog dropdown, when the
    # rule was created that way (ADR-0046 follow-up). Bypasses
    # label lookup by name entirely when set; absent
    # (both None) for a hand-typed rule, which keeps resolving `device`/`app`
    # as a label exactly as before -- purely additive.
    family_link_device_id: Mapped[str | None] = mapped_column(String, nullable=True)
    family_link_app_package: Mapped[str | None] = mapped_column(String, nullable=True)
    # The menu the child picks from at claim time, when there's more than one option
    # (ADR-0046 follow-up) -- JSON [{"package": ..., "label": ...}, ...]. Empty/absent
    # means nothing to choose: family_link_app_package above (or the PR #76 single-app
    # value) already says the whole story, exactly as before this existed.
    family_link_app_choices: Mapped[str | None] = mapped_column(String, nullable=True)
    family_link_offer_whole_device: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Rules sharing this value give one reward in several places (ADR-0066): same child,
    # same lists, one provider each. None = a rule on its own. Added later: nullable, so
    # ADR-0025's additive repair adds it on start-up.
    bundle_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class HandedBackProvider(Base):
    """A screen-time system a parent manages in its own app again (ADR-0070): Kids-TaDa reads it
    but writes nothing there. One row per provider handed back; no row means Kids-TaDa manages
    it, as before this existed.
    """

    __tablename__ = "handed_back_providers"

    provider: Mapped[str] = mapped_column(String, primary_key=True)


class ScreenTimeReward(Base):
    """One screen-time reward earned on one day by one rule (ADR-0046, step 1).

    At most one per rule per day — the unique key is what makes earning it idempotent
    under repeated polls and double taps (same idea as ADR-0005). The rule's fields are
    copied in, so the history stays readable after a rule is edited or deleted.

    Status comes from timestamps, like `CoinBonus`:
    * pending   — none set: shown on the kiosk, the child can tap to claim it;
    * claimed   — `claimed_at`: waiting for a parent to grant it in Family Link;
    * granted   — `granted_at` too: the parent ticked it as done;
    * revoked   — `revoked_at` on an unclaimed reward: the list stopped being complete
      (a task was undone or added) or its rule was switched off. It comes back to
      pending if the list is complete again the same day. A claimed reward is never
      revoked automatically.
    * on_hold   — claimed, and `held_reason` set: the provider's module refused to grant
      it on its own and a parent must decide (no allowed hours today, or a PC locked by a
      parent -- ADR-0048, ADR-0066).
    * declined  — `declined_at`: a parent decided not to grant it. Final.
    """

    __tablename__ = "screen_time_rewards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    reward_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    provider: Mapped[str] = mapped_column(
        String, nullable=False, default="family_link", server_default="family_link"
    )
    task_list_id: Mapped[str] = mapped_column(String, nullable=False)
    task_list_label: Mapped[str] = mapped_column(String, nullable=False, default="")
    # Copied from the rule at reward-creation time, same as device/app/provider.
    extra_task_lists: Mapped[str | None] = mapped_column(String, nullable=True)
    device: Mapped[str] = mapped_column(String, nullable=False)
    app: Mapped[str | None] = mapped_column(String, nullable=True)
    # Copied from the rule at reward-creation time, same as device/app/provider.
    family_link_device_id: Mapped[str | None] = mapped_column(String, nullable=True)
    # The chosen app, when there was a choice to make -- set at claim time, not sync time
    # (ADR-0046 follow-up). Set at sync time instead, like device/app, when there was only
    # ever one possible outcome (0 or 1 effective option -- see screen_time.py).
    family_link_app_package: Mapped[str | None] = mapped_column(String, nullable=True)
    # The menu copied from the rule, only when there actually was a choice to make (2+
    # effective options); empty/absent means family_link_app_package above is already
    # final. JSON [{"package": ..., "label": ...}, ...].
    family_link_app_choices: Mapped[str | None] = mapped_column(String, nullable=True)
    family_link_offer_whole_device: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Why the automatic grant was held for a parent (e.g. "not_playable_today"); None
    # otherwise. Added later: nullable, so ADR-0025's additive repair adds it on start-up.
    held_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    # Copied from the rule: rewards of one day sharing it are claimed together (ADR-0066).
    bundle_id: Mapped[str | None] = mapped_column(String, nullable=True)
    declined_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("rule_id", "reward_date", name="uq_screen_time_reward_per_rule_per_day"),
    )


class MemorySample(Base):
    """One memory reading, taken every few minutes (ADR-0054): a container's own memory in MiB
    (`container` is its name), or the NAS's available memory (`container` = "nas-available").
    Measure only: nothing alerts on it yet. Kept as long as MemorySettings says."""

    __tablename__ = "memory_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    taken_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    container: Mapped[str] = mapped_column(String, nullable=False, index=True)
    mib: Mapped[int] = mapped_column(Integer, nullable=False)


class MemoryHour(Base):
    """What is left of the readings older than 90 days (ADR-0085): one line per hour and container,
    with the lowest and the highest, so a short peak is still seen."""

    __tablename__ = "memory_hours"

    container: Mapped[str] = mapped_column(String, primary_key=True)
    hour: Mapped[datetime] = mapped_column(DateTime, primary_key=True, index=True)
    lowest_mib: Mapped[int] = mapped_column(Integer, nullable=False)
    average_mib: Mapped[int] = mapped_column(Integer, nullable=False)
    highest_mib: Mapped[int] = mapped_column(Integer, nullable=False)


class MemorySettings(Base):
    """How many days of measurements are kept: row `global` for the memory (ADR-0054), row `disk` for the
    disk space (ADR-0086). No row means the default."""

    __tablename__ = "memory_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    keep_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)


class DiskDay(Base):
    """What one part of Kids-TaDa takes on the NAS's disk, once a day (ADR-0086): `item` is a database file's name,
    `files` (the rest of its data folder), `gifs` and `exports` (the main module's, apart) or `program`
    (the container itself). `container` = "nas" holds
    the disk's own `free` and `total`. The last measurement of the day stays."""

    __tablename__ = "disk_days"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    container: Mapped[str] = mapped_column(String, primary_key=True)
    item: Mapped[str] = mapped_column(String, primary_key=True)
    bytes: Mapped[int] = mapped_column(Integer, nullable=False)


class TaskSourceSettings(Base):
    """Where a child's task lists come from (ADR-0063): `google` (Google Tasks is the master,
    Kids-TaDa keeps a local copy) or `builtin` (lists edited in Admin). One row per child, `id`
    being the child's. No row yet means "not chosen" (see app/services/task_lists.py). A row
    `global` is from when one choice counted for the whole household."""

    __tablename__ = "task_source_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    source: Mapped[str] = mapped_column(String, nullable=False, default="google")
    changed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TaskList(Base):
    """One list of tasks for one child (ADR-0063): a section on the kiosk.

    Either a built-in list (`origin` "builtin", id `kt-…`) or Kids-TaDa's copy of a Google
    Tasks list (`origin` "google", Google's own list id). Keeping Google's id is what lets a
    household switch to built-in lists with nothing to translate: occurrences, coins and
    screen-time rules (ADR-0046) already point at it.

    `days` is seven "0"/"1" characters, Monday first (`date.weekday()` order). Nothing is
    ever hard-deleted: `deleted_at` hides a list, and `set_aside` hides a built-in list the
    household kept out of Google when switching to Google (it comes back with built-in).
    """

    __tablename__ = "task_lists"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    label: Mapped[str] = mapped_column(String, nullable=False)
    days: Mapped[str] = mapped_column(String, nullable=False, default="1111111")
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    origin: Mapped[str] = mapped_column(String, nullable=False, default="builtin")
    # The list's full Google title (day code included), for a copy; None for a built-in list.
    google_title: Mapped[str | None] = mapped_column(String, nullable=True)
    set_aside: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class TaskItem(Base):
    """One task in a `TaskList` (ADR-0063). Same id rule as the list: Google's own task id
    for a copy, `kt-…` for one made in Admin. `time` is an optional "HH:MM" that places the
    task on the kiosk; a copied Google task keeps its time in its title instead (ADR-0009)."""

    __tablename__ = "task_items"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    list_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    time: Mapped[str | None] = mapped_column(String, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


# --- Records for the family stats (ADR-0064, step 1) -------------------------------------
# Each one starts on the day it was introduced: older periods have no rows and the stats say
# "not recorded yet" rather than showing zero.


class RewardPurchase(Base):
    """A reward as it was the moment a parent bought it (ADR-0064). The reward's own row only
    holds `redeemed_at` and today's title and price, so renaming or re-pricing it afterwards
    would rewrite past purchases. An undo sets `undone_at`; the row stays, like everywhere else
    in the ledger. `owner_id` is the reward's list (a child, or the common bucket, ADR-0013);
    `child_id` is the child the ledger row was written under (for the common bucket, the first
    pooled child, as `_debit_transaction_child_id` picks)."""

    __tablename__ = "reward_purchases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reward_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    owner_id: Mapped[str] = mapped_column(String, nullable=False)
    child_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    coin_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TaskDayCount(Base):
    """How many tasks one of a child's lists had on a day, and how many were done (ADR-0064).
    Only done tasks are stored elsewhere, so "8 of 10" could not be known afterwards. Rewritten
    on every look at the child's tasks that day, and once more just before midnight, so the
    last write is the day's final state. `label` is the list's name on that day."""

    __tablename__ = "task_day_counts"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    list_id: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    label: Mapped[str] = mapped_column(String, nullable=False)
    tasks_total: Mapped[int] = mapped_column(Integer, nullable=False)
    tasks_done: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class PlayTimeDay(Base):
    """Minutes a child actually played on a day, copied from a provider's module (ADR-0064).
    Steam only for now (its module keeps a running total per day); Family Link once its usage
    can be read. An estimate, as the provider's own figure is: see the Steam module's
    `DailyBaseline`."""

    __tablename__ = "play_time_days"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    provider: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class UsageDay(Base):
    """How long a child used an app on a day, as a screen-time service gives it (ADR-0088). An empty
    `app_id` is that service's own total, there for every day that was read, also a day without a
    screen. Kept 400 days."""

    __tablename__ = "usage_days"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    provider: Mapped[str] = mapped_column(String, primary_key=True)
    app_id: Mapped[str] = mapped_column(String, primary_key=True)
    seconds: Mapped[int] = mapped_column(Integer, nullable=False)


class UsageHour(Base):
    """The same per hour, an estimate: what was added between two readings (ADR-0088). Kept 90 days."""

    __tablename__ = "usage_hours"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    hour: Mapped[datetime] = mapped_column(DateTime, primary_key=True)  # its start, UTC
    provider: Mapped[str] = mapped_column(String, primary_key=True)
    app_id: Mapped[str] = mapped_column(String, primary_key=True)
    seconds: Mapped[int] = mapped_column(Integer, nullable=False)


class UsageApp(Base):
    """An app's or game's name and picture, as its service gives them (ADR-0088)."""

    __tablename__ = "usage_apps"

    provider: Mapped[str] = mapped_column(String, primary_key=True)
    app_id: Mapped[str] = mapped_column(String, primary_key=True)
    label: Mapped[str | None] = mapped_column(String, nullable=True)
    icon: Mapped[str | None] = mapped_column(String, nullable=True)


class UsageCheck(Base):
    """When a child's use was last read from a service, and how that went (ADR-0088)."""

    __tablename__ = "usage_checks"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)
    provider: Mapped[str] = mapped_column(String, primary_key=True)
    state: Mapped[str] = mapped_column(String, nullable=False)  # waiting, ok, failed or not_linked
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # UTC
    # A parent emptied the figures: no day before this one is read again.
    not_before: Mapped[date | None] = mapped_column(Date, nullable=True)


class GifSettings(Base):
    """How many approved GIFs are kept at most, chosen in Admin (ADR-0067). A single row, written
    the first time a parent changes it; without it, the default in `services/gifs.py` applies.
    """

    __tablename__ = "gif_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    max_kept: Mapped[int] = mapped_column(Integer, nullable=False)


class GiphyConnection(Base):
    """The household's Giphy API key, pasted in Admin (ADR-0068). A single row; no row means not
    connected, which is fine: Giphy is optional. No endpoint ever returns the key.
    """

    __tablename__ = "giphy_connection"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    api_key: Mapped[str] = mapped_column(EncryptedString, nullable=False)  # ADR-0069
    refused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # Giphy's latest answer


class GiphyPause(Base):
    """A row here: a parent switched Giphy off for now. The key stays (ADR-0068), so switching it on
    again takes one tap. A table of its own, because a new column would need a database update."""

    __tablename__ = "giphy_pause"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    paused_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class GifDownloadSettings(Base):
    """How many new GIFs one download brings per child, chosen in Admin (ADR-0067). A single row, written
    the first time a parent changes it. A table of its own rather than a column of `gif_settings`: a new
    table appears by itself, a new column waits for the one-click update (ADR-0025).
    """

    __tablename__ = "gif_download_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    per_child: Mapped[int] = mapped_column(Integer, nullable=False)


class HomeworkSettings(Base):
    """The extra coins for homework done in advance, chosen in Admin (ADR-0023). A single row, written
    the first time a parent changes it; without it, the default in `services/homework.py` applies.
    """

    __tablename__ = "homework_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    ahead_bonus_coins: Mapped[int] = mapped_column(Integer, nullable=False)


class HiddenHistoryEntry(Base):
    """A history entry a parent deleted in Admin (ADR-0067).

    The entry's own row stays, because Stats count it and some rows still decide something
    (a homework completion is what stops the same homework from paying twice). It is only left
    out of Admin's lists. `item_id` is text because homework ids are the provider's own.
    """

    __tablename__ = "hidden_history"

    kind: Mapped[str] = mapped_column(String, primary_key=True)
    item_id: Mapped[str] = mapped_column(String, primary_key=True)
    hidden_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class HouseholdChild(Base):
    """A child of the household, added and edited in Admin (ADR-0078). At start and after each
    change, `services/household.py` copies these rows into `settings.children`, which the rest of
    the code reads. A removed child keeps its row, and everything under its id: it can come back.
    """

    __tablename__ = "household_children"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    color: Mapped[str] = mapped_column(String, nullable=False)
    coin_pool: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Google Tasks only; both empty for a child whose lists are Kids-TaDa's own.
    task_list_prefix: Mapped[str] = mapped_column(String, nullable=False, default="")
    # The name of a file in secrets/, not what is in it.
    google_file: Mapped[str] = mapped_column(String, nullable=False, default="")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class HiddenFromMainScreen(Base):
    """A child who is not on the main kiosk, chosen in Admin (Système → Enfants, ADR-0079). No row
    means shown. Only the kiosk leaves them out: tasks, coins and history go on as before.
    """

    __tablename__ = "hidden_from_main_screen"

    child_id: Mapped[str] = mapped_column(String, primary_key=True)


class HouseholdSettings(Base):
    """The household's coins, homework window and school module (ADR-0078). A single row, made
    at the first start and changed in Admin.
    """

    __tablename__ = "household_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    default_coin_value: Mapped[int] = mapped_column(Integer, nullable=False)
    homework_coin_value: Mapped[int] = mapped_column(Integer, nullable=False)
    grade_coin_value: Mapped[int] = mapped_column(Integer, nullable=False)
    document_filing_coins: Mapped[int] = mapped_column(Integer, nullable=False)
    homework_base_horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    homework_max_extra_days: Mapped[int] = mapped_column(Integer, nullable=False)
    school_module: Mapped[str] = mapped_column(String, nullable=False)


class KeptSignIn(Base):
    """A switched-off module whose saved sign-in a parent chose to keep (ADR-0089): not asked again."""

    __tablename__ = "kept_sign_ins"

    container: Mapped[str] = mapped_column(String, primary_key=True)
    kept_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class AdminCode(Base):
    """The 6-digit code asked before Admin opens (ADR-0049). A single row; no row means no code."""

    __tablename__ = "admin_code"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="global")
    code_hash: Mapped[str] = mapped_column(EncryptedString, nullable=False)  # ADR-0069
    failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wait_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AdminDevice(Base):
    """A device that gave the code. The value itself is only in its cookie."""

    __tablename__ = "admin_devices"

    fingerprint: Mapped[str] = mapped_column(String, primary_key=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime, nullable=False)
