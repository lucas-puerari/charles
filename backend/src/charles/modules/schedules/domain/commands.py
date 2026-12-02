"""Schedules commands. ``agent_exists``: whether the agent is there, read by the caller.

``active_from``/``active_to`` (``HH:MM`` local, an interval only) and ``weekdays_only`` keep a schedule to active
hours and days; ``change_command`` (a shell command, at most 1000 characters) has it run only when its output changed;
``max_run_minutes`` (``None``: no limit) is how long each of its runs may take.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field
from datetime import datetime

from charles.core.module.domain.commands import Command
from charles.modules.schedules.domain.model import AgentRun


@dataclass(frozen=True)
class CreateSchedule(Command):
    """Create a schedule: every ``every_minutes`` or daily at ``daily_at`` (exactly one); returns its id."""

    agent_id: int
    agent_exists: bool
    every_minutes: int | None = None
    daily_at: str | None = None
    enabled: bool = True
    active_from: str | None = None
    active_to: str | None = None
    weekdays_only: bool = False
    change_command: str | None = None
    max_run_minutes: int | None = None


@dataclass(frozen=True)
class UpdateSchedule(Command):
    """Replace a schedule's definition; its timing restarts from now."""

    schedule_id: int
    agent_id: int
    agent_exists: bool
    every_minutes: int | None = None
    daily_at: str | None = None
    enabled: bool = True
    active_from: str | None = None
    active_to: str | None = None
    weekdays_only: bool = False
    change_command: str | None = None
    max_run_minutes: int | None = None


@dataclass(frozen=True)
class DeleteSchedule(Command):
    """Delete a schedule; its past runs stay, unlinked."""

    schedule_id: int


@dataclass(frozen=True)
class RunScheduleNow(Command):
    """Run a schedule now, paused or not, without moving its next time.

    Read outside the module as for ``RunDueSchedules``: whether a run of it is active, its agent's run (``None``:
    gone), the workspace folders and the project documentation.
    """

    schedule_id: int
    busy: bool
    agent: AgentRun | None
    workspace_folders: tuple[str, ...]
    docs_page: tuple[str, str, str] | None


@dataclass(frozen=True)
class RunDueSchedules(Command):
    """Fire every enabled schedule due at ``at``; returns how many were due.

    What firing reads outside the module comes with it: ``busy`` (schedules with a run queued or running),
    ``agents`` (what a run of each agent starts from), the workspace folders and the project documentation; for the
    schedules with a change command, ``change_keys`` (the fingerprint of its output, ``None`` or missing: unknown)
    and ``last_run_ok`` (those whose last run ended well).
    """

    at: datetime
    busy: frozenset[int]
    agents: Mapping[int, AgentRun]
    workspace_folders: tuple[str, ...]
    docs_page: tuple[str, str, str] | None
    change_keys: Mapping[int, str | None] = field(default_factory=dict)
    last_run_ok: frozenset[int] = frozenset()
