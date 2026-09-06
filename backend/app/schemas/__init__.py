"""Pydantic response models for the public API."""
from typing import Literal

from pydantic import BaseModel

TimeBand = Literal["matin", "apres_midi", "soir", "nuit"]


class TaskOut(BaseModel):
    id: str
    summary: str
    completed: bool
    start_iso: str | None = None
    section_label: str | None = None


class TasksResponse(BaseModel):
    tasks: list[TaskOut]
    coins: int
    coins_today: int


class CompleteTaskResponse(BaseModel):
    coins_awarded: int
    balance: int
    coins_today: int


class UndoTaskResponse(BaseModel):
    coins_removed: int
    balance: int
    coins_today: int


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
    coins_today: int
