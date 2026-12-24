"""Pydantic response models for the public API."""
from typing import Literal

from pydantic import BaseModel, Field

TimeBand = Literal[
    "06:00", "07:00", "08:00", "09:00", "10:00", "11:00", "12:00", "13:00", "14:00",
    "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", "21:00", "22:00",
]


class TaskOut(BaseModel):
    id: str
    summary: str
    completed: bool
    completed_at: str | None = None  # None unless completed=True, and unset again on a parent's undo
    start_iso: str | None = None
    section_label: str | None = None
    section_id: str | None = None
    # The task's place in its list when the parent set the order (built-in lists, ADR-0063);
    # None for Google, whose tasks the kiosk orders by time then title.
    order: int | None = None


class ListIssueOut(BaseModel):
    """A Google Tasks list whose title doesn't follow the "DAYCODE - Childname -
    Label" convention (ADR-0019) — still matched to the child (backward
    compatible), but flagged so a parent knows what to rename it to."""

    list_title: str
    reason: str
    suggestion: str
    # `reason` as a code and its values, for Admin to translate (ADR-0051).
    code: str = ""
    params: dict[str, str | int] = {}


class TaskSetupOut(BaseModel):
    """Why a child has no task at all today (ADR-0056). `state` is one of: ok, token_missing,
    token_invalid, api_disabled, unreachable, no_matching_list, no_list_today, and for built-in
    lists (ADR-0063) no_builtin_list. List titles
    are the only Google data in it — never a task, a token or a path."""

    state: str
    match_rule: str = ""
    lists_seen: list[str] = []
    matched_lists: list[str] = []
    closest: str | None = None


class GoogleConnectionOut(BaseModel):
    state: str  # token_missing, token_invalid, api_disabled or unreachable
    failing_since: str
    alert: bool


class TasksResponse(BaseModel):
    tasks: list[TaskOut]
    coins: int
    coins_gained_today: int
    coins_lost_today: int
    list_issues: list[ListIssueOut] = []
    # Only when `tasks` is empty; None otherwise, and from a backend older than ADR-0056.
    setup: TaskSetupOut | None = None
    # Only while Google Tasks is the source and isn't answering (ADR-0063): the tasks above
    # then come from the local copy, and `alert` says when the kiosk shows its pop-up.
    google_connection: GoogleConnectionOut | None = None


class CompleteTaskResponse(BaseModel):
    coins_awarded: int
    balance: int
    coins_gained_today: int
    coins_lost_today: int


class UndoTaskResponse(BaseModel):
    coins_removed: int
    balance: int
    coins_gained_today: int
    coins_lost_today: int


class CreateBonusRequest(BaseModel):
    amount: int
    time_band: TimeBand
    message: str | None = None


class BonusOut(BaseModel):
    id: int
    child_id: str
    amount: int
    time_band: str
    message: str | None
    claimed: bool
    revoked: bool
    created_at: str


class ClaimBonusResponse(BaseModel):
    coins_awarded: int
    balance: int
    coins_gained_today: int
    coins_lost_today: int


class AdjustCoinsRequest(BaseModel):
    amount: int
    reason: str | None = None
    when: Literal["today", "yesterday"] = "today"


class AdjustCoinsResponse(BaseModel):
    amount_applied: int
    balance: int
    coins_gained_today: int
    coins_lost_today: int


class ListenTaskIn(BaseModel):
    child_id: str
    task_id: str  # today's occurrence id, as returned by GET /children/{id}/tasks
    summary: str
    list_label: str = ""  # the name of its list, shown above it


class CreateCountdownRequest(BaseModel):
    child_id: str | None = None  # required unless pool=True
    pool: bool = False
    label: str = ""  # required for stop/classic; listen builds one from its tasks when empty
    duration_seconds: int
    penalty_coins: int
    mode: Literal["stop", "listen"] | None = None  # None = classic countdown (ack any time)
    source: Literal["kiosk", "admin"] = "admin"
    listen_tasks: list[ListenTaskIn] = []
    extra_tasks: list[str] = []


class SuperHeroEnabledIn(BaseModel):
    enabled: bool


class SuperHeroImageIn(BaseModel):
    mode: Literal["stop", "listen"]
    image: str  # an id from SUPER_HERO_IMAGES[mode], or "none" (text only)


class UpdateCountdownRequest(BaseModel):
    label: str | None = None
    duration_seconds: int | None = None
    penalty_coins: int | None = None


class ListenTaskOut(BaseModel):
    child_id: str
    task_id: str
    summary: str
    list_label: str = ""  # empty for one started before lists were kept
    done: bool


class ExtraTaskOut(BaseModel):
    label: str
    done: bool


class SuperStopOptionIn(BaseModel):
    child_id: str
    label: str


class SuperStopOptionOut(BaseModel):
    id: int
    child_id: str
    label: str


class CountdownOut(BaseModel):
    id: int
    child_id: str | None
    pool: bool
    label: str
    duration_seconds: int
    grace_seconds: int
    penalty_coins: int
    started_at: str
    acknowledged: bool
    penalty_applied: bool
    penalty_source: str | None
    cancelled: bool
    superseded: bool
    mode: str | None = None
    source: str | None = None
    listen_tasks: list[ListenTaskOut] = []
    tasks_elsewhere: int = 0  # still to do by children who aren't on the screen that asks
    extra_tasks: list[ExtraTaskOut] = []
    applied_penalty_coins: int | None = None


class CountdownActionResponse(BaseModel):
    countdown: CountdownOut
    balance: int
    coins_gained_today: int
    coins_lost_today: int


class GifCandidateOut(BaseModel):
    id: int
    child_id: str
    title: str
    keyword: str
    downloaded_at: str


class ApprovedGifOut(BaseModel):
    id: int
    child_id: str
    title: str
    keyword: str
    url: str


class GifStatsOut(BaseModel):
    pending_count: int
    approved_count: int
    giphy_max_kept_on_disk: int
    daily_download_hour: int  # local to `timezone` — when run_daily_gif_download fires next
    timezone: str
    per_download: int  # new GIFs per child and per download
    per_download_max: int  # what Giphy's hourly limit allows, shared between the children below
    children_with_keywords: int
    giphy: Literal["not_set", "ok", "paused", "refused"]  # never the key itself


class GiphyPausedIn(BaseModel):
    paused: bool


class GiphyKeyRequest(BaseModel):
    """`repr=False`: the key never ends up in a log."""
    api_key: str = Field(min_length=1, max_length=200, repr=False)


class UpdateGifSettingsRequest(BaseModel):
    """Only what is given changes."""
    max_kept: int | None = Field(default=None, ge=1, le=10_000)
    per_download: int | None = Field(default=None, ge=1)


class DecideGifRequest(BaseModel):
    decision: Literal["keep", "discard"]


class DecideGifsRequest(DecideGifRequest):
    # The ones the parent was told about: a GIF downloaded meanwhile still waits for its own answer.
    ids: list[int] = Field(max_length=10_000)


class GiphyKeywordsOut(BaseModel):
    child_id: str
    keywords: list[str]
    is_override: bool  # True if this came from the Admin app, False if it's the .env default


class UpdateGiphyKeywordsRequest(BaseModel):
    keywords: list[str]


class GifDownloadResultOut(BaseModel):
    child_id: str
    downloaded: int


class CreateRewardRequest(BaseModel):
    title: str
    coin_cost: int


class UpdateRewardRequest(BaseModel):
    title: str | None = None
    coin_cost: int | None = None


class MoveRewardRequest(BaseModel):
    direction: Literal["up", "down"]


class RewardOut(BaseModel):
    id: int
    child_id: str
    title: str
    coin_cost: int
    position: int
    redeemed: bool
    affordable: bool  # current balance >= coin_cost — drives the neutral/green styling
    created_at: str
    redeemed_at: str | None = None  # naive UTC, like created_at


# ─── Screen-time rewards (ADR-0046) ──────────────────────────────────────────


class TaskGroupOut(BaseModel):
    """One of a child's Google Tasks lists, as offered when a parent sets up a rule."""

    id: str
    label: str
    title: str


class IncentiveProviderOut(BaseModel):
    """A system screen time is granted in (Family Link, Steam, Family Safety)."""

    id: str
    label: str
    target_label: str
    item_label: str
    automatic: bool
    # Whether Admin's rule form can fetch a live catalog of devices/apps (Family Link only).
    catalog: bool = False
    # False: a parent manages it in its own app, Kids-TaDa writes nothing there (ADR-0070).
    managed: bool = True
    # Whether its module is set up here: Admin gives it a page (ADR-0082).
    configured: bool = True


class ProviderManagedRequest(BaseModel):
    managed: bool


class ScreenTimeAppChoice(BaseModel):
    """One entry in the menu a child picks from at claim time (ADR-0046 follow-up)."""

    package: str
    label: str


class ScreenTimeTaskListRef(BaseModel):
    """One of the lists a rule requires (ADR-0046 follow-up: a rule can require several)."""

    id: str
    label: str


class ScreenTimeExtraTarget(BaseModel):
    """Another place the same finished lists give time in (ADR-0066): its own minutes."""

    provider: str
    device: str
    app: str | None = None
    minutes: int


class CreateScreenTimeRuleRequest(BaseModel):
    # Required: the parent always picks where the time is granted (INCENTIVE_PROVIDERS).
    provider: str
    # Every task of every one of these lists must be done today to earn the reward --
    # usually just one.
    task_list_ids: list[str]
    device: str
    app: str | None = None
    minutes: int
    # The real Family Link device id, when picked from the live catalog dropdown instead
    # of typed -- optional, bypasses .env label lookup at grant time.
    device_id: str | None = None
    # The menu the child picks from at claim time -- 0, 1 or several apps, plus whether
    # "whole device" is offered too. A single app still goes here, not `app_package`.
    app_choices: list[ScreenTimeAppChoice] = []
    offer_whole_device: bool = False
    # Places to give time in as well, one rule each, claimed together (ADR-0066).
    also: list[ScreenTimeExtraTarget] = []


class UpdateScreenTimeRuleRequest(BaseModel):
    device: str
    app: str | None = None
    minutes: int
    active: bool
    device_id: str | None = None
    app_choices: list[ScreenTimeAppChoice] = []
    offer_whole_device: bool = False


class ScreenTimeRuleOut(BaseModel):
    id: int
    child_id: str
    provider: str
    task_list_id: str
    task_list_label: str
    # Every targeted list, primary included -- always at least one entry.
    task_lists: list[ScreenTimeTaskListRef] = []
    device: str
    app: str | None
    device_id: str | None = None
    app_choices: list[ScreenTimeAppChoice] = []
    offer_whole_device: bool = False
    minutes: int
    active: bool
    # Rules sharing it give one reward in several places (ADR-0066); None = on its own.
    bundle_id: str | None = None


class ScreenTimeRewardOut(BaseModel):
    id: int
    rule_id: int
    child_id: str
    reward_date: str
    provider: str
    task_list_id: str
    task_list_label: str
    task_lists: list[ScreenTimeTaskListRef] = []
    device: str
    app: str | None
    # The menu to choose from, only when there was one (2+ effective options) and the
    # child hasn't claimed yet -- empty once `app` above is already final.
    app_choices: list[ScreenTimeAppChoice] = []
    offer_whole_device: bool = False
    minutes: int
    # pending | claimed | on_hold | granted | declined | revoked — see ScreenTimeReward's docstring.
    status: str
    # Why it's on hold for a parent (e.g. "not_playable_today"), else None.
    held_reason: str | None = None
    # Today's rewards sharing it are one card on the kiosk, claimed together (ADR-0066).
    bundle_id: str | None = None
    claimed_at: str | None
    granted_at: str | None
