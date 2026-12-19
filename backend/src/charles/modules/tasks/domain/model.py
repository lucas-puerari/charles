"""Task aggregate: a run Charles starts, a CLI headless in a worktree of a project (the table is still ``task``).

States: ``queued`` -> ``running`` -> ``done`` or ``failed`` (a run that cannot start fails from ``queued``).
The session id is chosen up front (``--session-id``) so the run is linked to its agent session immediately,
with no plugin or hook in the CLI.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
from typing import Protocol

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.module.domain.model import BaseAggregateRoot
from charles.modules.tasks.domain.events import RunFinished
from charles.modules.tasks.domain.events import RunStarted

RESULT_MAX = 2000
# How Claude Code reports a request that failed, in place of the rest of its answer.
API_ERROR = "API Error: "
# How a CLI says its plan or provider stopped serving it until a reset, in its own words: Claude Code ("You've hit
# your limit", "5-hour limit reached", "Claude AI usage limit reached"), Codex ("You've hit your usage limit"), pi
# on Codex ("The usage limit has been reached"), OpenAI ("You exceeded your current quota"). Not "Context limit
# reached": that session is full, which no reset fixes.
USAGE_LIMIT_MARKS = (
    "hit your limit",
    "hit your usage limit",
    "usage limit reached",
    "usage limit has been reached",
    "5-hour limit reached",
    "weekly limit reached",
    "exceeded your current quota",
)
# Only a short answer is read as a limit message: a long one is the agent's work, which may well talk about limits.
USAGE_LIMIT_MAX = 600
# A TUI's frames and bars (box drawing and block characters), stripped from a line shown as text.
_FRAME = re.compile(r"[\u2500-\u259f]+")
TITLE_MAX = 300
_SHA = re.compile(r"[0-9a-f]{40}")


class RunRules(Protocol):
    """Which CLIs Charles starts (``charles.integrations.agent_cli.rules`` provides it)."""

    def check_cli(self, cli: str) -> None:
        """Raise ``DomainValidationError`` for a CLI Charles cannot start."""
        ...


@dataclass(frozen=True)
class RunContext:
    """Where a run may go, read by the caller from the workspace and providers modules.

    ``workspace_folders``: in order (a run works inside one of them). ``docs_page``: ``(title, url, how to read
    it)`` of the project documentation when a docs provider is active.
    """

    workspace_folders: tuple[str, ...]
    docs_page: tuple[str, str, str] | None = None


def inside(path: str, folders: Iterable[str]) -> bool:
    """Is ``path`` one of the folders or inside one of them?"""
    target = Path(path).resolve()
    return any(target == Path(f) or target.is_relative_to(Path(f)) for f in folders)


def with_docs(prompt: str, docs: tuple[str, str, str] | None) -> str:
    """The prompt, pointing the agent at the project documentation (``(title, url, how)``) when there is one."""
    if docs is None:
        return prompt
    title, url, how = docs
    return f"{prompt}\n\nProject documentation ({how}): {title} {url}"


@dataclass(frozen=True)
class Launch:
    """A run's process, started: where it works and the CLI session id it was given (``None``: its CLI takes none)."""

    pid: int
    workdir: str
    session_external_id: str | None


class LaunchError(Exception):
    """A run's process could not be started; the message is the run's result."""


class RunLauncher(Protocol):
    """Starts and follows runs' processes (the runner provides it)."""

    def launch(self, task: "Task") -> Launch:
        """Prepare the run's folder and start its CLI; ``LaunchError`` when it cannot."""
        ...

    def watch(self, run_id: int, project_dir: str, launch: Launch) -> None:
        """Follow the process until it ends, then finish the run.

        Raises when it cannot follow it; the process is then stopped, and the caller fails the run.
        """
        ...

    def still_running(self, pid: int, cli: str | None) -> bool:
        """Is ``pid`` alive and still that CLI's process? When it cannot tell: yes."""
        ...

    def adopt(self, task: "Task") -> bool:
        """Follow again a running run a previous Charles started, when its terminal outlived it.

        True when it is followed again (it stays running), False when there is nothing to follow.
        """
        ...

    def release_later(self, leftovers: list["Leftover"]) -> None:
        """In the background, remove ended runs' worktrees when nothing would be lost, adding each note to its run.

        Returns at once (git can take minutes) and never raises.
        """
        ...


@dataclass(frozen=True)
class Leftover:
    """The worktree an ended run left behind, to remove when nothing would be lost."""

    run_id: int
    workdir: str
    project_dir: str


class Task(BaseAggregateRoot):
    """A run: a prompt for a CLI in a project, with its outcome.

    ``allowed_tools``: permission rules its CLI may use without asking. ``resume_external_id``: the CLI session a
    run continuing a proposal resumes, in ``worktree_path``. ``max_run_minutes``: how long it may take before the
    runner closes it as failed (``None``: no limit).
    """

    id: int | None

    def __init__(  # ruff: ignore[too-many-parameters]
        self,
        *,
        title: str,
        prompt: str,
        project_dir: str,
        created_at: datetime,
        updated_at: datetime,
        cli: str | None = None,
        model: str | None = None,
        effort: str | None = None,
        allowed_tools: list[str] | None = None,
        mode: str = "manual",
        status: str = "queued",
        session_id: int | None = None,
        source_item_id: int | None = None,
        agent_id: int | None = None,
        schedule_id: int | None = None,
        prompt_id: int | None = None,
        prompt_version: int | None = None,
        result: str | None = None,
        worktree_path: str | None = None,
        pid: int | None = None,
        exit_code: int | None = None,
        claimed_at: datetime | None = None,
        finished_at: datetime | None = None,
        proposal_id: int | None = None,
        resume_external_id: str | None = None,
        clean_sha: str | None = None,
        max_run_minutes: int | None = None,
    ) -> None:
        """A run as stored; use :meth:`queue` for a new one."""
        super().__init__()
        self.id = None
        self.title, self.prompt, self.project_dir = title, prompt, project_dir
        self.cli, self.model, self.effort = cli, model, effort
        self.allowed_tools = allowed_tools if allowed_tools is not None else []
        self.mode, self.status = mode, status
        self.session_id, self.source_item_id, self.agent_id = session_id, source_item_id, agent_id
        self.schedule_id, self.prompt_id, self.prompt_version = schedule_id, prompt_id, prompt_version
        self.result, self.worktree_path, self.pid, self.exit_code = result, worktree_path, pid, exit_code
        self.created_at, self.updated_at = created_at, updated_at
        self.claimed_at, self.finished_at = claimed_at, finished_at
        self.proposal_id, self.resume_external_id = proposal_id, resume_external_id
        self.clean_sha, self.max_run_minutes = clean_sha, max_run_minutes

    @classmethod
    def queue(  # ruff: ignore[too-many-parameters]
        cls,
        *,
        title: str,
        prompt: str,
        project_dir: str,
        cli: str,
        model: str | None,
        effort: str | None,
        allowed_tools: Iterable[str] | None,
        agent_id: int | None,
        schedule_id: int | None,
        source_item_id: int | None,
        prompt_id: int | None,
        prompt_version: int | None,
        at: datetime,
        context: RunContext,
        rules: RunRules,
        max_run_minutes: int | None = None,
    ) -> "Task":
        """A run waiting for the runner, inside the workspace.

        Checked in this order: a CLI Charles can start, a workspace set up, ``project_dir`` inside it
        (``DomainValidationError``). The prompt points the agent at the project documentation when there is one.
        """
        rules.check_cli(cli)
        folders = context.workspace_folders
        if not folders:
            raise DomainValidationError("Set up the workspace in Preferences first: sessions only run inside it")
        if not inside(project_dir, folders):
            raise DomainValidationError(f"{project_dir} is outside the workspace")
        prompt = with_docs(prompt, context.docs_page)
        return cls(
            title=title[:TITLE_MAX],
            prompt=prompt,
            project_dir=project_dir,
            cli=cli,
            model=model,
            effort=effort,
            allowed_tools=list(allowed_tools or []),
            agent_id=agent_id,
            schedule_id=schedule_id,
            source_item_id=source_item_id,
            prompt_id=prompt_id,
            prompt_version=prompt_version,
            mode="auto",
            status="queued",
            created_at=at,
            updated_at=at,
            max_run_minutes=max_run_minutes,
        )

    def start(self, *, pid: int, workdir: str, session_external_id: str | None, at: datetime) -> None:
        """Its process started in ``workdir``; ``session_external_id``: the CLI session it was given, if any."""
        self.status, self.pid, self.worktree_path = "running", pid, workdir
        self.claimed_at = self.updated_at = at
        self.events.append(
            RunStarted(
                run_id=self.id,
                cli=self.cli,
                session_external_id=session_external_id,
                workdir=workdir,
                title=self.title,
            )
        )

    def link_session(self, session_id: int) -> None:
        """Its agent session is recorded (``sessions`` answers ``RunStarted``)."""
        self.session_id = session_id

    def fail_to_start(self, reason: str, at: datetime, *, hand_back: bool = True) -> None:
        """It could not start (or can no longer be followed): failed, the reason as its result.

        ``hand_back``: the reason goes to the proposal it continued (see ``RunFinished``).
        """
        self.status, self.result = "failed", reason[:RESULT_MAX]
        self.finished_at = self.updated_at = at
        self.events.append(
            RunFinished(run_id=self.id, ok=False, proposal_id=self.proposal_id, output=reason, hand_back=hand_back)
        )

    def orphan(self, reason: str, at: datetime, *, hand_back: bool = True) -> None:
        """Its process can no longer be followed: failed, with no process to follow.

        A previous Charles left it running, or its watcher could not start.
        """
        self.fail_to_start(reason, at, hand_back=hand_back)
        self.pid = None

    def mark_clean(self, sha: str, at: datetime) -> None:
        """The agent reviewed commit ``sha`` and found nothing to report; only while it is at work.

        Raises:
            DomainValidationError: ``sha`` is not a full commit id (40 hex characters).
            InvalidOperationError: The run is not running (a verdict comes from the agent, before it ends).
        """
        sha = sha.strip().lower()
        if not _SHA.fullmatch(sha):
            raise DomainValidationError("Give the full commit id you reviewed (40 hex characters)")
        if self.status != "running":
            raise InvalidOperationError("Only a running review can say it found nothing to report")
        self.clean_sha, self.updated_at = sha, at

    def add_note(self, note: str, at: datetime) -> None:
        """Add a note after its result (what became of its worktree); the tail is kept."""
        self.result = (f"{self.result}\n\n{note}" if self.result else note)[-RESULT_MAX:]
        self.updated_at = at

    def finish(self, *, exit_code: int, output: str | None, at: datetime, note: str | None = None) -> None:
        """Its process ended: done on exit code 0, failed otherwise or when its answer is an error.

        An error answer ends on an API error, or is the CLI's usage limit message.
        A CLI whose request failed (the computer slept, the API was overloaded) or that hit its plan's limit still
        exits 0, with the error as its answer. The tail of the output, then ``note``, is its result; the output goes
        to the proposal it continued.
        """
        # Its last line, like an API error: a short answer that only mentions a limit earlier is the agent's work.
        lines = (output or "").strip().splitlines()
        limit = usage_limit(lines[-1]) if lines and len(output or "") <= USAGE_LIMIT_MAX else None
        ok = exit_code == 0 and not _ends_on_api_error(output) and limit is None
        result = "\n\n".join(part for part in (output, note) if part)
        self.exit_code, self.pid = exit_code, None
        self.status = "done" if ok else "failed"
        self.result = (result or "")[-RESULT_MAX:] or None
        self.finished_at = self.updated_at = at
        self.events.append(
            RunFinished(run_id=self.id, ok=ok, proposal_id=self.proposal_id, output=output, usage_limit=limit)
        )


def usage_limit(text: str | None) -> str | None:
    """The last line of ``text`` saying the CLI hit a usage limit, frames and extra spaces stripped; else ``None``."""
    for line in reversed((text or "").splitlines()):
        clean = " ".join(_FRAME.sub(" ", line).split())
        if any(mark in clean.casefold() for mark in USAGE_LIMIT_MARKS):
            return clean
    return None


def _ends_on_api_error(output: str | None) -> bool:
    """The answer's last line is the CLI's report of a failed request (``API Error: ...``)."""
    lines = (output or "").strip().splitlines()
    return bool(lines) and API_ERROR in lines[-1]


@dataclass
class Busy:
    """What running runs hold: CLI sessions, agents, and agents with a resumed session at work.

    A run that resumes a CLI session waits while that session, or another run of the same agent, is running:
    two processes on one session, or on one agent's worktrees and memory, would race. Likewise a run of an
    agent waits while a resumed run of that agent works.
    """

    sessions: set[str]
    agents: set[int]
    resuming: set[int]

    @classmethod
    def of(cls, running: list[Task], sessions: set[str]) -> "Busy":
        """What ``running`` holds; ``sessions``: the CLI session ids of their agent sessions."""
        return cls(
            sessions=sessions,
            agents={t.agent_id for t in running if t.agent_id is not None},
            resuming={t.agent_id for t in running if t.resume_external_id and t.agent_id is not None},
        )

    def holds(self, task: Task) -> bool:
        """Must this queued run wait?"""
        if task.resume_external_id:
            return task.resume_external_id in self.sessions or task.agent_id in self.agents
        return task.agent_id in self.resuming

    def add(self, task: Task) -> None:
        """A run just started: what it holds."""
        if task.status != "running":
            return
        if task.resume_external_id:
            self.sessions.add(task.resume_external_id)
        if task.agent_id is not None:
            self.agents.add(task.agent_id)
            if task.resume_external_id:
                self.resuming.add(task.agent_id)
