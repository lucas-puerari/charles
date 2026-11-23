"""Schedule aggregate: an agent run across the workspace every N minutes or daily at a local time.

The live loop checks them: when ``next_run_at`` is due, a run is queued unless the schedule still
has one queued or running (that time is skipped, never made up later). The run starts in the first
workspace folder and the agent is told it may work in the git repositories of every folder.
"""

from dataclasses import dataclass
from dataclasses import field
from datetime import UTC
from datetime import datetime
from datetime import time
from datetime import timedelta
import logging
import re

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.core.time import aware
from charles.modules.schedules.domain.events import ScheduleFired

log = logging.getLogger(__name__)

MIN_EVERY_MINUTES = 5
MAX_EVERY_MINUTES = 7 * 24 * 60
_DAILY = re.compile(r"(?P<h>\d{2}):(?P<m>\d{2})")


def parse_daily(value: str) -> time:
    """``HH:MM`` (24h) to a time of day."""
    match = _DAILY.fullmatch(value)
    if match is None or int(match["h"]) > 23 or int(match["m"]) > 59:  # ruff: ignore[magic-value-comparison]
        raise DomainValidationError(f"Daily time must be HH:MM (24h), got {value!r}")
    return time(int(match["h"]), int(match["m"]))


def validate(every_minutes: int | None, daily_at: str | None) -> None:
    """Exactly one kind of timing, within bounds."""
    if (every_minutes is None) == (daily_at is None):
        raise DomainValidationError("Choose either an interval or a daily time")
    if every_minutes is not None and not MIN_EVERY_MINUTES <= every_minutes <= MAX_EVERY_MINUTES:
        raise DomainValidationError(f"The interval must be between {MIN_EVERY_MINUTES} minutes and 7 days")
    if daily_at is not None:
        parse_daily(daily_at)


def workspace_prompt(prompt: str, folders: list[str]) -> str:
    """The agent's prompt, then where it may work."""
    scope = f"You may work across the git repositories in all workspace folders: {', '.join(folders)}."
    return "\n\n".join(p for p in (prompt.strip(), scope) if p)


@dataclass(frozen=True)
class AgentRun:
    """What a run of an agent starts from, read when the schedule fires (edits apply to the next run)."""

    agent_id: int
    name: str
    cli: str
    model: str | None
    effort: str | None
    allowed_tools: tuple[str, ...]
    prompt: str = field(repr=False)
    prompt_id: int | None
    prompt_version: int | None


class Schedule(BaseAggregateRoot):
    """An agent run across the workspace at set times.

    Every ``every_minutes``, or daily at ``daily_at`` (``HH:MM`` local). ``enabled`` pauses it.
    """

    id: int | None

    def __init__(  # ruff: ignore[too-many-arguments]
        self,
        *,
        agent_id: int,
        created_at: datetime,
        updated_at: datetime,
        every_minutes: int | None = None,
        daily_at: str | None = None,
        enabled: bool = True,
        next_run_at: datetime | None = None,
    ) -> None:
        """A schedule as stored; use :meth:`create` for input to validate."""
        super().__init__()
        self.id = None
        self.agent_id = agent_id
        self.every_minutes, self.daily_at, self.enabled = every_minutes, daily_at, enabled
        self.next_run_at = next_run_at
        self.created_at, self.updated_at = created_at, updated_at

    @classmethod
    def create(  # ruff: ignore[too-many-arguments]
        cls,
        *,
        agent_id: int,
        every_minutes: int | None,
        daily_at: str | None,
        enabled: bool,
        at: datetime,
        agent_exists: bool,
    ) -> "Schedule":
        """A new schedule; its first run is at its first time, not now."""
        schedule = cls(agent_id=agent_id, created_at=at, updated_at=at)
        schedule.define(
            agent_id=agent_id,
            every_minutes=every_minutes,
            daily_at=daily_at,
            enabled=enabled,
            at=at,
            agent_exists=agent_exists,
        )
        return schedule

    def define(  # ruff: ignore[too-many-arguments]
        self,
        *,
        agent_id: int,
        every_minutes: int | None,
        daily_at: str | None,
        enabled: bool,
        at: datetime,
        agent_exists: bool,
    ) -> None:
        """Replace the definition; the timing restarts from ``at`` (nothing runs right away).

        Checked in this order: the agent exists (``NotFoundError``), then the timing (``DomainValidationError``).
        """
        if not agent_exists:
            raise NotFoundError("Agent not found")
        validate(every_minutes, daily_at)
        self.agent_id, self.every_minutes, self.daily_at, self.enabled = agent_id, every_minutes, daily_at, enabled
        self.updated_at = at
        self.next_run_at = self.next_run(at)

    def next_run(self, after: datetime, anchor: datetime | None = None) -> datetime | None:
        """First time strictly after ``after``; ``None`` while paused.

        Intervals keep their rhythm from ``anchor`` (the time that just fired): missed times are skipped.
        Daily times are local wall-clock times, so they follow daylight saving changes.
        """
        if not self.enabled:
            return None
        if self.every_minutes:
            step = timedelta(minutes=self.every_minutes)
            start = anchor or after
            return start + step * ((after - start) // step + 1)
        at = parse_daily(self.daily_at or "")
        today = after.astimezone().date()
        candidate = datetime.combine(today, at).astimezone(UTC)  # naive local -> aware
        if candidate <= after:
            candidate = datetime.combine(today + timedelta(days=1), at).astimezone(UTC)
        return candidate

    def fire(
        self,
        *,
        busy: bool,
        agent: AgentRun | None,
        workspace_folders: tuple[str, ...],
        docs_page: tuple[str, str, str] | None,
    ) -> bool:
        """Its time came: ask for its run (``ScheduleFired``); ``False`` when this time is skipped.

        Skipped while a run of it is still queued or running (``busy``), when its agent is gone, and when no
        workspace folder is set up. The run starts in the first folder; the agent may work across all of them.
        """
        assert self.id is not None  # ruff: ignore[assert] - only stored schedules come due
        problem = self._cannot_run(busy=busy, agent=agent, workspace_folders=workspace_folders)
        if problem is not None:
            # A run still going is the normal case of a short interval; the others need someone to fix them.
            log.log(
                logging.INFO if busy else logging.WARNING, "schedule %s: %s, this time is skipped", self.id, problem
            )
            return False
        assert agent is not None  # ruff: ignore[assert] - _cannot_run said why otherwise
        self._ask_for_run(agent, workspace_folders, docs_page, how="scheduled")
        return True

    def run_now(
        self,
        *,
        busy: bool,
        agent: AgentRun | None,
        workspace_folders: tuple[str, ...],
        docs_page: tuple[str, str, str] | None,
    ) -> None:
        """You asked for a run now (``ScheduleFired``), paused or not; its next time stays as it was.

        Raises:
            InvalidOperationError: A run of it is still queued or running.
            DomainValidationError: Its agent is gone, or no workspace folder is set up.
        """
        assert self.id is not None  # ruff: ignore[assert] - only stored schedules are run
        problem = self._cannot_run(busy=busy, agent=agent, workspace_folders=workspace_folders)
        if busy:
            raise InvalidOperationError(f"Cannot run it now: {problem}")
        if problem is not None:
            raise DomainValidationError(f"Cannot run it now: {problem}")
        assert agent is not None  # ruff: ignore[assert] - _cannot_run said why otherwise
        self._ask_for_run(agent, workspace_folders, docs_page, how="manual")

    @staticmethod
    def _cannot_run(*, busy: bool, agent: AgentRun | None, workspace_folders: tuple[str, ...]) -> str | None:
        """Why a run of it cannot start now, or ``None``."""
        if busy:
            return "a run of it is still running or queued"
        if not workspace_folders:
            return "no workspace folder is set up"
        if agent is None:
            return "its agent is gone"
        return None

    def _ask_for_run(
        self, agent: AgentRun, workspace_folders: tuple[str, ...], docs_page: tuple[str, str, str] | None, *, how: str
    ) -> None:
        """Raise ``ScheduleFired``: the run starts in the first folder; the agent may work across all of them."""
        assert self.id is not None  # ruff: ignore[assert] - callers checked
        self.events.append(
            ScheduleFired(
                schedule_id=self.id,
                title=f"{agent.name} ({how})",
                prompt=workspace_prompt(agent.prompt, list(workspace_folders)),
                project_dir=workspace_folders[0],
                cli=agent.cli,
                model=agent.model,
                effort=agent.effort,
                allowed_tools=agent.allowed_tools,
                agent_id=agent.agent_id,
                prompt_id=agent.prompt_id,
                prompt_version=agent.prompt_version,
                workspace_folders=workspace_folders,
                docs_page=docs_page,
            )
        )

    def advance(self, at: datetime) -> None:
        """Move on to the next time after ``at``, keeping an interval's rhythm from the time that fired."""
        self.next_run_at = self.next_run(at, anchor=aware(self.next_run_at))
