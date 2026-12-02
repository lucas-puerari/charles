"""Schedule aggregate: an agent run across the workspace every N minutes or daily at a local time.

The live loop checks them: when ``next_run_at`` is due, a run is queued unless the schedule still
has one queued or running (that time is skipped, never made up later). The run starts in the first
workspace folder and the agent is told it may work in the git repositories of every folder.

An interval may be kept to active hours (``active_from`` to ``active_to``, local) and any schedule to weekdays:
a time outside them moves to the next opening.

A schedule with a ``change_command`` skips a time when nothing changed: the caller runs the command and gives the
fingerprint of what it printed (``change_key``); the same fingerprint as the last run's, after a run that ended
well, skips. Any doubt runs: an unknown fingerprint, a last run that failed, and a last run 2 hours ago or more.

A schedule with ``max_run_minutes`` gives its runs that long: past it, the runner closes the run as failed, so a
run stuck on a hung CLI or network call does not keep the schedule busy (and skipping its times) for hours.
"""

from dataclasses import dataclass
from dataclasses import field
from datetime import UTC
from datetime import date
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
SATURDAY = 5
MAX_CHANGE_COMMAND = 1000
FORCE_RUN_AFTER = timedelta(hours=2)
MIN_RUN_MINUTES = 5
MAX_RUN_MINUTES = 24 * 60
_DAILY = re.compile(r"(?P<h>\d{2}):(?P<m>\d{2})")


def _parse_time(value: str, what: str) -> time:
    """``HH:MM`` (24h) to a time of day; ``what`` names it in the error."""
    match = _DAILY.fullmatch(value)
    if match is None or int(match["h"]) > 23 or int(match["m"]) > 59:  # ruff: ignore[magic-value-comparison]
        raise DomainValidationError(f"{what} must be HH:MM (24h), got {value!r}")
    return time(int(match["h"]), int(match["m"]))


def parse_daily(value: str) -> time:
    """``HH:MM`` (24h) to a time of day."""
    return _parse_time(value, "Daily time")


def validate(
    every_minutes: int | None, daily_at: str | None, active_from: str | None = None, active_to: str | None = None
) -> None:
    """Exactly one kind of timing, within bounds; active hours only for an interval, both bounds, in order."""
    if (every_minutes is None) == (daily_at is None):
        raise DomainValidationError("Choose either an interval or a daily time")
    if every_minutes is not None and not MIN_EVERY_MINUTES <= every_minutes <= MAX_EVERY_MINUTES:
        raise DomainValidationError(f"The interval must be between {MIN_EVERY_MINUTES} minutes and 7 days")
    if daily_at is not None:
        parse_daily(daily_at)
    if active_from is None and active_to is None:
        return
    if daily_at is not None:
        raise DomainValidationError("Active hours apply only to an interval")
    if active_from is None or active_to is None:
        raise DomainValidationError("Active hours need both a start and an end")
    if _parse_time(active_from, "Start of active hours") >= _parse_time(active_to, "End of active hours"):
        raise DomainValidationError("Active hours must start before they end, on the same day")


def _local(day: date, at: time) -> datetime:
    """A local wall-clock time on ``day``, in UTC (naive local -> aware)."""
    return datetime.combine(day, at).astimezone(UTC)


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

    Every ``every_minutes``, or daily at ``daily_at`` (``HH:MM`` local). ``enabled`` pauses it. An interval runs only
    from ``active_from`` to ``active_to`` (``HH:MM`` local, the end excluded) when they are set, and any schedule only
    Monday to Friday with ``weekdays_only``.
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
        active_from: str | None = None,
        active_to: str | None = None,
        weekdays_only: bool = False,
        change_command: str | None = None,
        change_key: str | None = None,
        fired_at: datetime | None = None,
        skipped_at: datetime | None = None,
        max_run_minutes: int | None = None,
    ) -> None:
        """A schedule as stored; use :meth:`create` for input to validate."""
        super().__init__()
        self.id = None
        self.agent_id = agent_id
        self.every_minutes, self.daily_at, self.enabled = every_minutes, daily_at, enabled
        self.active_from, self.active_to, self.weekdays_only = active_from, active_to, weekdays_only
        self.change_command, self.change_key = change_command, change_key
        self.fired_at, self.skipped_at = fired_at, skipped_at
        self.max_run_minutes = max_run_minutes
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
        active_from: str | None = None,
        active_to: str | None = None,
        weekdays_only: bool = False,
        change_command: str | None = None,
        max_run_minutes: int | None = None,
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
            active_from=active_from,
            active_to=active_to,
            weekdays_only=weekdays_only,
            change_command=change_command,
            max_run_minutes=max_run_minutes,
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
        active_from: str | None = None,
        active_to: str | None = None,
        weekdays_only: bool = False,
        change_command: str | None = None,
        max_run_minutes: int | None = None,
    ) -> None:
        """Replace the definition; the timing restarts from ``at`` (nothing runs right away).

        Checked in this order: the agent exists (``NotFoundError``), then the timing, the change command and the
        longest run, ``MIN_RUN_MINUTES`` to ``MAX_RUN_MINUTES`` or ``None`` for no limit (``DomainValidationError``).
        A new change command forgets the last fingerprint, so its next time runs.
        """
        if not agent_exists:
            raise NotFoundError("Agent not found")
        validate(every_minutes, daily_at, active_from, active_to)
        command = (change_command or "").strip() or None
        if command is not None and len(command) > MAX_CHANGE_COMMAND:
            raise DomainValidationError(f"The change command must be at most {MAX_CHANGE_COMMAND} characters")
        if max_run_minutes is not None and not MIN_RUN_MINUTES <= max_run_minutes <= MAX_RUN_MINUTES:
            raise DomainValidationError(
                f"A run's longest time must be {MIN_RUN_MINUTES} to {MAX_RUN_MINUTES} minutes, or none for no limit"
            )
        self.agent_id, self.every_minutes, self.daily_at, self.enabled = agent_id, every_minutes, daily_at, enabled
        self.active_from, self.active_to, self.weekdays_only = active_from, active_to, weekdays_only
        self.max_run_minutes = max_run_minutes
        if command != self.change_command:
            self.change_command, self.change_key = command, None
        self.updated_at = at
        self.next_run_at = self.next_run(at)

    def next_run(self, after: datetime, anchor: datetime | None = None) -> datetime | None:
        """First allowed time strictly after ``after``; ``None`` while paused.

        Intervals keep their rhythm from ``anchor`` (the time that just fired): missed times are skipped. One outside
        the active hours or days moves to their next opening, and the rhythm restarts from there.
        Daily times are local wall-clock times, so they follow daylight saving changes; one on a weekend moves to
        Monday when only weekdays are allowed.
        """
        if not self.enabled:
            return None
        if self.every_minutes:
            step = timedelta(minutes=self.every_minutes)
            start = anchor or after
            return self._within_active_hours(start + step * ((after - start) // step + 1))
        at = parse_daily(self.daily_at or "")
        day = after.astimezone().date()
        if _local(day, at) <= after:
            day += timedelta(days=1)
        return _local(self._allowed_day(day), at)

    def _allowed_day(self, day: date) -> date:
        """``day``, or the Monday after it when only weekdays are allowed and it is a weekend."""
        while self.weekdays_only and day.weekday() >= SATURDAY:
            day += timedelta(days=1)
        return day

    def _hours_on(self, day: date) -> tuple[datetime, datetime]:
        """When the active hours of ``day`` open and close (the whole day without them)."""
        if self.active_from is None or self.active_to is None:
            return _local(day, time()), _local(day + timedelta(days=1), time())
        opening, closing = _parse_time(self.active_from, "Active hours"), _parse_time(self.active_to, "Active hours")
        return _local(day, opening), _local(day, closing)

    def _within_active_hours(self, candidate: datetime) -> datetime:
        """``candidate`` if its day and hour are allowed, else the next opening of the active hours."""
        day = self._allowed_day(candidate.astimezone().date())
        opening, closing = self._hours_on(day)
        if candidate >= closing:  # after today's hours: the next allowed day's
            opening, _ = self._hours_on(self._allowed_day(day + timedelta(days=1)))
        return max(candidate, opening)

    def fire(  # ruff: ignore[too-many-arguments]
        self,
        *,
        at: datetime,
        busy: bool,
        agent: AgentRun | None,
        workspace_folders: tuple[str, ...],
        docs_page: tuple[str, str, str] | None,
        change_key: str | None = None,
        last_run_ok: bool = False,
    ) -> bool:
        """Its time came: ask for its run (``ScheduleFired``); ``False`` when this time is skipped.

        Skipped while a run of it is still queued or running (``busy``), when its agent is gone, and when no
        workspace folder is set up. The run starts in the first folder; the agent may work across all of them.
        Then skipped when nothing changed (see :meth:`_nothing_changed`): ``change_key`` is the fingerprint of
        its change command's output now (``None``: unknown), ``last_run_ok`` whether its last run ended well.
        Firing keeps that fingerprint (an unknown one clears it) and the time.
        """
        assert self.id is not None  # ruff: ignore[assert] - only stored schedules come due
        problem = self._cannot_run(busy=busy, agent=agent, workspace_folders=workspace_folders)
        if problem is not None:
            # A run still going is the normal case of a short interval; the others need someone to fix them.
            log.log(
                logging.INFO if busy else logging.WARNING, "schedule %s: %s, this time is skipped", self.id, problem
            )
            return False
        if self._nothing_changed(change_key, last_run_ok=last_run_ok, at=at):
            log.info("schedule %s: nothing changed since its last run, this time is skipped", self.id)
            self.skipped_at = at
            return False
        assert agent is not None  # ruff: ignore[assert] - _cannot_run said why otherwise
        self.change_key, self.fired_at = change_key, at
        self._ask_for_run(agent, workspace_folders, docs_page, how="scheduled")
        return True

    def _nothing_changed(self, change_key: str | None, *, last_run_ok: bool, at: datetime) -> bool:
        """Whether this time can be skipped: only when everything says so.

        It has a change command, whose output is known and the same as when it last fired, its last run ended
        well, and it fired less than ``FORCE_RUN_AFTER`` ago (a check that never changes still runs it then).
        """
        return (
            self.change_command is not None
            and change_key is not None
            and change_key == self.change_key
            and last_run_ok
            and self.fired_at is not None
            and at - aware(self.fired_at) < FORCE_RUN_AFTER
        )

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
                max_run_minutes=self.max_run_minutes,
            )
        )

    def advance(self, at: datetime) -> None:
        """Move on to the next time after ``at``, keeping an interval's rhythm from the time that fired."""
        self.next_run_at = self.next_run(at, anchor=aware(self.next_run_at))
