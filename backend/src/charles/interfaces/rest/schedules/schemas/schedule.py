"""Schedules schemas."""

from pydantic import BaseModel
from pydantic import Field

from charles.interfaces.rest.runs.schemas.run import RunOut
from charles.interfaces.rest.schemas import UtcDatetime


class ScheduleIn(BaseModel):
    """A schedule's definition (the whole of it: create and replace)."""

    agent_id: int
    every_minutes: int | None = None
    daily_at: str | None = Field(default=None, max_length=5)
    enabled: bool = True
    active_from: str | None = Field(default=None, max_length=5)
    active_to: str | None = Field(default=None, max_length=5)
    weekdays_only: bool = False
    change_command: str | None = Field(default=None, max_length=1000)
    max_run_minutes: int | None = None


class ScheduleOut(BaseModel):
    """A schedule, with when it runs next and how its last run went."""

    id: int
    agent_id: int
    agent_name: str
    every_minutes: int | None
    daily_at: str | None
    enabled: bool
    active_from: str | None
    active_to: str | None
    weekdays_only: bool
    change_command: str | None
    max_run_minutes: int | None
    next_run_at: UtcDatetime
    fired_at: UtcDatetime
    skipped_at: UtcDatetime
    created_at: UtcDatetime
    updated_at: UtcDatetime
    last_run: RunOut | None
    runs: int
    failed_runs: int
