"""Sessions domain: the ``AgentSession`` aggregate, its usage per day, the ingest cursors and the transcript chunks.

The aggregate keeps metadata, counters and pointers. Its conversation is archived beside it as its CLI wrote it,
compressed (:class:`TranscriptChunk`, see ``charles.modules.sessions.service.archive``).
"""

from dataclasses import dataclass
from dataclasses import field
from datetime import UTC
from datetime import date
from datetime import datetime
import shlex
from typing import Any
from typing import Literal

from charles.core.exceptions import InvalidOperationError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.core.module.domain.model import BaseModel
from charles.core.time import aware
from charles.modules.sessions.domain.events import CharlesSessionRecorded

USAGE_FIELDS = ("requests", "turns", "tokens_in", "tokens_out", "cache_read", "cache_write", "cost")
TITLE_MAX = 300

Trigger = Literal["manual", "automatic"]
Source = Literal["internal", "external"]
Activity = Literal["online", "offline"]

# Where a session came from: ``terminal`` (found on disk, started outside Charles), ``charles`` (a run Charles started)
# or ``charles-run`` (seen in Charles' terminal, so started with ``charles run``). The console shows the last two.
CHARLES_RUN = "charles-run"
NOT_RUNNING = "The session is not running: resume it to continue"
SHOWN_ORIGINS = ("charles", CHARLES_RUN)

RESUME = {
    "claude": "claude --resume {id}",
    "codex": "codex resume {id}",
    "opencode": "opencode --session {id}",
    "pi": "pi --session {id}",
}


@dataclass
class Usage:
    """Additive usage counters."""

    requests: int = 0
    turns: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cache_read: int = 0
    cache_write: int = 0
    cost: float = 0.0

    def is_zero(self) -> bool:
        """True when every counter is zero."""
        return not any(getattr(self, name) for name in USAGE_FIELDS)


@dataclass
class SessionDelta:
    """Everything one ingest pass learned about a session."""

    project_dir: str | None = None
    title: str | None = None
    model: str | None = None
    started_at: datetime | None = None
    last_event_at: datetime | None = None
    status: str | None = None
    status_at: datetime | None = None
    source_path: str | None = None
    headless: bool = False
    # Tokens the last request sent (input, cache read and cache write): how full its context is now.
    context_tokens: int | None = None
    daily: dict[date, Usage] = field(default_factory=dict)

    def usage_for(self, day: date) -> Usage:
        """Counters bucket for ``day``, created on demand."""
        return self.daily.setdefault(day, Usage())

    def see(self, ts: datetime) -> None:
        """Track first and last activity."""
        if self.started_at is None or ts < self.started_at:
            self.started_at = ts
        if self.last_event_at is None or ts > self.last_event_at:
            self.last_event_at = ts

    def set_status(self, status: str, ts: datetime) -> None:
        """Keep the most recent status."""
        if self.status_at is None or ts >= self.status_at:
            self.status, self.status_at = status, ts


@dataclass(frozen=True)
class TranscriptChunk:
    """Bytes ``start`` to ``end`` of a session's source as its CLI wrote them (``raw_bytes`` long), compressed.

    ``data`` stays out of ``repr``: a transcript can hold secrets, and the bus logs a failing command.
    """

    start: int
    end: int
    raw_bytes: int
    data: bytes = field(repr=False)


@dataclass(frozen=True)
class SessionTotals:
    """A session as a CLI that keeps running totals reports it (opencode): its metadata and its totals so far."""

    external_id: str
    project_dir: str | None
    title: str | None
    model: str | None
    started_at: datetime
    updated_at: datetime
    tokens_in: int = 0
    tokens_out: int = 0
    cache_read: int = 0
    cache_write: int = 0
    cost: float = 0.0
    context_tokens: int | None = None


@dataclass(frozen=True)
class LiveSession:
    """A session whose process runs now; every field but ``pid`` only when its source knows it.

    ``terminal``: the tmux session of Charles' own server its process runs in, if any (Charles can type into it).
    ``run_id``: the Charles run that terminal belongs to, if it is a run's.
    """

    external_id: str
    pid: int
    status: str | None = None
    status_at: datetime | None = None
    project_dir: str | None = None
    title: str | None = None
    started_at: datetime | None = None
    terminal: str | None = None
    run_id: int | None = None


class SessionUsageDaily(BaseModel):
    """Token usage of one session on one local day: the unit Insights aggregates."""

    _id_field = "day"

    def __init__(self, *, session_id: int, day: date, usage: Usage | None = None) -> None:
        """The counters of ``session_id`` on ``day`` (zero unless ``usage`` is given)."""
        start = usage or Usage()
        self.session_id = session_id
        self.day = day
        self.requests = start.requests
        self.turns = start.turns
        self.tokens_in = start.tokens_in
        self.tokens_out = start.tokens_out
        self.cache_read = start.cache_read
        self.cache_write = start.cache_write
        self.cost = start.cost

    def add(self, usage: Usage) -> None:
        """Add ``usage`` to the day's counters."""
        for name in USAGE_FIELDS:
            setattr(self, name, getattr(self, name) + getattr(usage, name))


class IngestCursor(BaseModel):
    """How far a source file or table has been read: byte offset, size and mtime seen, and reader state."""

    _id_field = "key"

    def __init__(  # ruff: ignore[too-many-parameters] - one keyword per stored column
        self,
        *,
        source: str,
        key: str,
        offset: int = 0,
        size: int = 0,
        mtime: float = 0.0,
        state: dict[str, Any] | None = None,
    ) -> None:
        """A cursor at ``offset`` (the start by default)."""
        self.source = source
        self.key = key
        self.offset = offset
        self.size = size
        self.mtime = mtime
        self.state: dict[str, Any] = {} if state is None else state

    def is_current(self, size: int, mtime: float) -> bool:
        """The source has not changed since the last pass.

        A trailing partial line keeps ``offset < size`` until it is completed, which changes size and
        mtime, so comparing those two is enough.
        """
        return size == self.size and mtime == self.mtime

    def advance(self, *, offset: int, size: int, mtime: float, state: dict[str, Any] | None = None) -> None:
        """Record a pass: read up to ``offset`` of a source of ``size`` and ``mtime`` (``state`` if given)."""
        self.offset, self.size, self.mtime = offset, size, mtime
        if state is not None:
            self.state = state


class AgentSession(BaseAggregateRoot):
    """A session of an agent CLI, observed passively or started by Charles.

    Its identity in the CLI is ``(cli, external_id)``; ``id`` is the key SQLite assigns.
    """

    id: int | None

    def __init__(  # ruff: ignore[too-many-parameters] - one keyword per stored column
        self,
        *,
        cli: str,
        external_id: str,
        project_dir: str | None = None,
        title: str | None = None,
        model: str | None = None,
        status: str = "idle",
        status_at: datetime | None = None,
        started_at: datetime | None = None,
        last_event_at: datetime | None = None,
        turns: int = 0,
        requests: int = 0,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cache_read: int = 0,
        cache_write: int = 0,
        cost: float = 0.0,
        source_path: str | None = None,
        origin: str = "terminal",
        pid: int | None = None,
        pid_started: str | None = None,
        online: bool = False,
        headless: bool = False,
        terminal: str | None = None,
        context_tokens: int = 0,
    ) -> None:
        """A session as stored; a new one starts idle, offline, with zero usage."""
        super().__init__()
        self.id = None
        self.cli = cli
        self.external_id = external_id
        self.project_dir = project_dir
        self.title = title
        self.model = model
        self.status = status
        self.status_at = status_at
        self.started_at = started_at
        self.last_event_at = last_event_at
        self.turns = turns
        self.requests = requests
        self.tokens_in = tokens_in
        self.tokens_out = tokens_out
        self.cache_read = cache_read
        self.cache_write = cache_write
        self.cost = cost
        self.source_path = source_path
        self.origin = origin
        self.pid = pid
        self.pid_started = pid_started
        self.online = online
        self.headless = headless
        self.terminal = terminal
        self.context_tokens = context_tokens

    # ------------------------------------------------------------------------------------------ reads

    @property
    def resume_command(self) -> str | None:
        """Shell command to reopen the session in its own CLI, if known."""
        template = RESUME.get(self.cli)
        if template is None:
            return None
        cmd = template.format(id=shlex.quote(self.external_id))
        return f"cd {shlex.quote(self.project_dir)} && {cmd}" if self.project_dir else cmd

    @property
    def activity(self) -> Activity:
        """``online`` while the session's process runs (claude registry, pi and opencode processes)."""
        return "online" if self.online else "offline"

    @property
    def controllable(self) -> bool:
        """Can Charles type into it? Only while it runs in a terminal of Charles' own (``charles run``, runs)."""
        return self.online and self.terminal is not None

    def check_input(self) -> str:
        """The terminal to type into now; ``InvalidOperationError`` when Charles cannot or must not type.

        A session runs, for the console, while it runs in Charles' terminal; it is not typed into while its agent
        works: the text would land in the middle of a turn.
        """
        if self.terminal is None or not self.online:
            raise InvalidOperationError(NOT_RUNNING)
        if self.status == "running":
            raise InvalidOperationError("The agent is working: write once it stops or asks you something")
        return self.terminal

    def classify(self, *, linked: bool, scheduled: bool) -> tuple[Trigger, Source]:
        """Trigger and source: ``linked`` when a task runs in it, ``scheduled`` when a schedule started it.

        A session is internal when Charles started it: its origin says so or a task run is linked to it.
        Internal runs are automatic when a schedule started them; external ones when their CLI ran headless.
        """
        internal = self.origin == "charles" or linked
        automatic = scheduled or (not internal and self.headless)
        return ("automatic" if automatic else "manual"), ("internal" if internal else "external")

    # ----------------------------------------------------------------------------------------- ingest

    def apply(self, delta: SessionDelta, *, live_owns_status: bool = False) -> dict[date, Usage]:
        """Merge what an ingest pass learned; returns the usage to book per day (non-zero days only).

        ``live_owns_status``: while the session's process is known (``pid``), its live source owns the
        status and the delta's status is ignored.
        """
        if delta.project_dir and not self.project_dir:
            self.project_dir = delta.project_dir
        if delta.title:
            self.title = delta.title[:TITLE_MAX]
        if delta.model:
            self.model = delta.model
        if delta.source_path:
            self.source_path = delta.source_path
        if delta.headless:  # sticky: a later chunk without the marker never clears it
            self.headless = True
        if delta.context_tokens is not None:  # a source is read in order: its last request is the latest
            self.context_tokens = delta.context_tokens
        started = aware(self.started_at)
        if delta.started_at and (started is None or delta.started_at < started):
            self.started_at = delta.started_at
        last = aware(self.last_event_at)
        if delta.last_event_at and (last is None or delta.last_event_at > last):
            self.last_event_at = delta.last_event_at
        status_at = aware(self.status_at)
        ignore_status = live_owns_status and self.pid is not None
        if (
            not ignore_status
            and delta.status
            and delta.status_at
            and (status_at is None or delta.status_at >= status_at)
        ):
            self.status, self.status_at = delta.status, delta.status_at
        booked: dict[date, Usage] = {}
        for day, usage in delta.daily.items():
            if usage.is_zero():
                continue
            for name in USAGE_FIELDS:
                setattr(self, name, getattr(self, name) + getattr(usage, name))
            booked[day] = usage
        return booked

    def delta_to(self, totals: SessionTotals) -> SessionDelta:
        """The delta that brings the session to ``totals``: the increase is booked on the day of the update."""
        increase = Usage(
            tokens_in=totals.tokens_in - self.tokens_in,
            tokens_out=totals.tokens_out - self.tokens_out,
            cache_read=totals.cache_read - self.cache_read,
            cache_write=totals.cache_write - self.cache_write,
            cost=totals.cost - self.cost,
        )
        delta = SessionDelta(
            project_dir=totals.project_dir,
            title=totals.title,
            model=totals.model,
            started_at=totals.started_at,
            last_event_at=totals.updated_at,
            context_tokens=totals.context_tokens,
        )
        delta.set_status("idle", totals.updated_at)
        delta.daily[totals.updated_at.astimezone().date()] = increase
        return delta

    def reset_usage(self) -> None:
        """Zero the counters before its source is read again from the start (the days go with them)."""
        for name in USAGE_FIELDS:
            setattr(self, name, 0.0 if name == "cost" else 0)

    # ------------------------------------------------------------------------------------------- live

    def mark_online(self, live: LiveSession) -> bool:
        """Its process runs: online with that pid, and what the live source knows. Returns whether it changed.

        Only online, status, pid and terminal count as a change; the rest fills in what is still missing.
        Seen in a run's terminal, it is that run's session (a CLI that takes no session id at start, as codex and
        opencode, is linked to its run this way): Charles's, and ``tasks`` links the run to it. Seen in Charles'
        terminal without a run, a session came from ``charles run``: its origin says so for good.
        """
        before = (self.online, self.status, self.pid, self.terminal)
        self.online, self.pid, self.terminal = True, live.pid, live.terminal
        if live.run_id is not None and self.origin != "charles" and self.id is not None:
            self.origin = "charles"
            self.events.append(CharlesSessionRecorded(run_id=live.run_id, session_id=self.id))
        if live.terminal is not None and self.origin == "terminal":
            self.origin = CHARLES_RUN  # sticky: it stays listed once its process ends
        if live.status:
            self.status = live.status
        if live.status_at:
            self.status_at = live.status_at
            if self.last_event_at is None or live.status_at > self.last_event_at.replace(tzinfo=UTC):
                self.last_event_at = live.status_at
        if not self.project_dir and live.project_dir is not None:
            self.project_dir = live.project_dir
        if not self.title and live.title is not None:
            self.title = live.title[:TITLE_MAX]
        if self.started_at is None:
            self.started_at = live.started_at
        return before != (self.online, self.status, self.pid, self.terminal)

    def mark_offline(self) -> None:
        """Its process ended."""
        self.online, self.pid, self.terminal = False, None, None

    def run_by_charles(self, *, project_dir: str, title: str) -> None:
        """Charles started it for a task run, in ``project_dir``."""
        self.origin, self.project_dir, self.status = "charles", project_dir, "running"
        self.title = title[:TITLE_MAX]
