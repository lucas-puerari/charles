"""The runner: starts queued runs in Charles' terminal, at most ``limit`` at a time, and follows them.

A run is the CLI's own TUI in a tmux session (``charles.integrations.tmux``): the user can answer it from
the console or attach to it, and the run ends when its turn does. The session goes back to idle after working, read
through ``SessionProbe`` (the sessions module, wired by the worker), and Charles closes it then; one stopped on a
question stays open for an answer. Charles needs tmux: without it a run fails to start.

It sends commands through a bus it builds per call (``bus``, so modules never import ``charles.app``), passing
itself as the ``run_launcher`` the start handler uses: it starts each CLI
(``charles.integrations.agent_cli.launcher``) in its worktree (``charles.integrations.git.worktree``) and watches it
on a thread. At startup it also cleans up after the runs a previous Charles left running (``reconcile_orphans``): it
fails them at once and removes their worktrees on a thread, so startup never waits for git.
"""

from collections.abc import Callable
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from datetime import timedelta
import logging
import threading
import time
from typing import Any
from typing import Protocol
import uuid

from charles.core.clock import as_utc
from charles.core.clock import now
from charles.core.exceptions import InvalidOperationError
from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.integrations.agent_cli import launcher
from charles.integrations.git import worktree
from charles.integrations.tmux import client as tmux
from charles.modules.tasks.domain.commands import FinishRun
from charles.modules.tasks.domain.commands import NoteRun
from charles.modules.tasks.domain.commands import ReconcileOrphans
from charles.modules.tasks.domain.commands import StartQueuedRuns
from charles.modules.tasks.domain.model import Launch
from charles.modules.tasks.domain.model import LaunchError
from charles.modules.tasks.domain.model import Leftover
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.domain.model import usage_limit
from charles.modules.tasks.repository import TaskRepository

log = logging.getLogger(__name__)

type BusFactory = Callable[[dict[str, Any]], MessageBus]

# How often a run in a terminal is checked, and how many checks in a row must find its turn over before it closes.
POLL_S = 2.0
IDLE_CHECKS = 2
# How long a TUI may take to show it takes input before a prompt is typed into it anyway.
READY_S = 30.0
# How long a run's session may stay unknown (its CLI not started yet, or stopped before it) before the run fails.
STARTUP_S = 300.0
CLOSED = "The session was closed before its turn ended."
NEVER_STARTED = "The CLI did not start its session in {} minutes. Its terminal showed:\n\n{}"
# Checks in a row a session stays on an error before its run fails (about a minute at ``POLL_S``): a CLI that gave
# up on its provider (a timeout, an outage) waits at its prompt forever, holding its schedule busy.
ERROR_CHECKS = 30
FAILED = "The agent stopped on an error. Its terminal showed:\n\n{}"
TIMED_OUT = "The run took longer than its {} minutes, so Charles closed it. Its terminal showed:\n\n{}"
# A run that stopped because its CLI hit a usage limit: the CLI, then its own line about it (when it resets).
LIMIT = "{} hit its usage limit, so the run stopped: {}"


@dataclass(frozen=True)
class Turn:
    """What the sessions module knows of a run's session now: its status and how many model requests it made.

    ``started``: its CLI wrote anything yet. Charles records a run's session as it starts it, so a session can be
    known before its CLI does anything (stuck on a dialog, say).
    """

    status: str
    requests: int
    started: bool = True


class SessionProbe(Protocol):
    """Reads a run's agent session (``charles.app.runs`` provides it from the sessions module)."""

    def turn(self, run_id: int, pid: int) -> Turn | None:
        """The session's status and requests, found by the run's link or by the pid of its CLI; ``None``: not yet."""
        ...

    def last_answer(self, run_id: int, pid: int, since: datetime) -> str | None:
        """The agent's last answer in the session since ``since``, read now from its CLI's files, or ``None``.

        A resumed session holds the answers of earlier runs: one of those is never this run's answer.
        """
        ...


class _Terminal:
    """A run in a tmux session: its CLI's TUI, closed once its turn ends (or by whoever closes it first)."""

    def __init__(  # ruff: ignore[too-many-parameters]
        self,
        run_id: int,
        pid: int,
        probe: SessionProbe,
        poll_s: float,
        since: datetime,
        typed: tuple[str, str] | None = None,
        cli: str | None = None,
        max_run_minutes: int | None = None,
        *,
        resumed: bool = False,
    ) -> None:
        """``typed``: a prompt to type into the TUI once its screen shows the mark, as ``(prompt, mark)``.

        ``max_run_minutes``: counted from ``since`` (when the run started, also for one adopted after a restart).
        ``resumed``: the run continues a session that already has requests; a new session starts from none.
        """
        self.run_id, self.pid, self.probe, self.poll_s, self.since = run_id, pid, probe, poll_s, since
        self.name = tmux.run_session_name(run_id)
        self.typed, self.cli, self.resumed = typed, cli, resumed
        self.max_run_minutes = max_run_minutes
        self.deadline = None if max_run_minutes is None else since + timedelta(minutes=max_run_minutes)

    def _type_prompt(self, prompt: str, mark: str) -> int | None:
        """Type the prompt once the TUI is ready (or after ``READY_S``); the session's requests before it, if known."""
        deadline = time.monotonic() + READY_S
        while time.monotonic() < deadline:
            try:
                if mark in tmux.screen(self.name):
                    break
            except tmux.TerminalError:
                return None  # gone already: wait() tells why
            time.sleep(min(self.poll_s, 0.5))
        turn = self.probe.turn(self.run_id, self.pid)
        try:
            tmux.send_text(self.name, prompt)
        except tmux.TerminalError:
            return None
        return None if turn is None else turn.requests

    def kill(self) -> None:
        tmux.close(self.name)

    def _last_lines(self, count: int = 15) -> str:
        """The terminal's last ``count`` non-blank lines, or empty when it cannot be read."""
        try:
            shown = tmux.screen(self.name)
        except tmux.TerminalError:
            return ""
        return "\n".join([line for line in shown.splitlines() if line.strip()][-count:])

    def _limit_or(self, why: str, shown: str) -> str:
        """``why`` the run fails, unless ``shown`` says its CLI hit a usage limit: then that, without the screen."""
        line = usage_limit(shown)
        return LIMIT.format(self.cli or "The CLI", line) if line else why

    def _stuck(self, started: float) -> str | None:
        """Why a run whose session is still unknown cannot start: its CLI waits for the person, or took too long."""
        try:
            shown = tmux.screen(self.name)
        except tmux.TerminalError:
            return None  # gone: the next check tells why
        why = launcher.blocked(self.cli, shown)
        if why is None and time.monotonic() - started > STARTUP_S:
            tail = "\n".join(shown.splitlines()[-15:])
            why = self._limit_or(NEVER_STARTED.format(round(STARTUP_S / 60), tail), tail)
        return why

    def wait(self) -> tuple[int, str | None]:
        """Exit code and the agent's last answer once the CLI exits, the session is closed, or its turn is over.

        The turn is over when the session is idle again after the agent answered (more requests than before its
        turn: none for a new session; for a resumed one, as many as when the prompt was typed or the session first
        seen), on ``IDLE_CHECKS`` checks in a row: a TUI that starts idle, or a session stopped on a question
        (``waiting``), stays open. Counting a new session from none matters when it is first seen late (the Mac
        asleep, the sessions read late): its turn may be over already. A session on an error for ``ERROR_CHECKS``
        checks in a row fails the run, and so does a run still going at its deadline (``max_run_minutes``); one
        whose turn is over by then (the Mac woke past it) ends as done.
        """
        first: int | None = None if self.resumed else 0
        idle_checks, error_checks, started = 0, 0, time.monotonic()
        if self.typed is not None:
            before = self._type_prompt(*self.typed)
            first = before if self.resumed else first
        while True:
            pane = tmux.pane(self.name)
            if pane is None:  # closed by someone else (the console, the user's terminal)
                answer = self.probe.last_answer(self.run_id, self.pid, self.since)
                return (0 if answer else 1), answer or CLOSED
            if pane.dead:
                answer = self.probe.last_answer(self.run_id, self.pid, self.since)
                if not answer and (line := usage_limit(self._last_lines())):
                    answer = LIMIT.format(self.cli or "The CLI", line)
                tmux.close(self.name)
                return pane.exit_status or 0, answer
            turn = self.probe.turn(self.run_id, self.pid)
            if (turn is None or not turn.started) and (why := self._stuck(started)) is not None:
                tmux.close(self.name)
                return 1, why
            over = False
            if turn is not None:
                first = turn.requests if first is None else first
                over = turn.status == "idle" and turn.requests > first
                idle_checks = idle_checks + 1 if over else 0
            late = self.deadline is not None and now() >= self.deadline
            if idle_checks >= IDLE_CHECKS or (late and over):
                answer = self.probe.last_answer(self.run_id, self.pid, self.since)
                tmux.close(self.name)
                return 0, answer
            if late:
                log.warning(
                    "run %s: past its %s minutes; its session was %s with %s requests (%s before its turn)",
                    self.run_id,
                    self.max_run_minutes,
                    "unknown" if turn is None else turn.status,
                    "no" if turn is None else turn.requests,
                    first,
                )
                timed_out = TIMED_OUT.format(self.max_run_minutes, self._last_lines())
                tmux.close(self.name)
                return 1, timed_out
            if turn is not None:
                error_checks = error_checks + 1 if turn.status == "error" else 0
                if error_checks >= ERROR_CHECKS:
                    lines = self._last_lines()
                    why = self._limit_or(FAILED.format(lines), lines)
                    tmux.close(self.name)
                    return 1, why
            time.sleep(self.poll_s)


def _resumes(task: Task) -> bool:
    """Whether the run continues its session (one Charles can resume) rather than starting a new one."""
    return bool(task.resume_external_id) and task.cli in launcher.RESUME_TEMPLATES


# Why a run cannot start without tmux (installed and at least ``tmux.MIN_VERSION``).
NO_TMUX = "Charles needs tmux {} or later to run agents: install it (brew install tmux)"


class Runner:
    """Starts queued runs in tmux, at most ``limit`` at a time (``RunLauncher`` of the domain).

    ``probe`` reads each run's session, so the run ends with its turn.
    """

    def __init__(  # ruff: ignore[too-many-parameters]
        self,
        database: Database,
        bus: BusFactory,
        limit: int = 5,
        *,
        probe: SessionProbe,
        poll_s: float = POLL_S,
        clis: Callable[[], Collection[str]] | None = None,
    ) -> None:
        """Bind the database and the bus factory (it takes the extra dependencies of the handlers).

        ``clis``: asked at each start, the CLIs it may start (``None``: any it knows); a run of another one fails.
        """
        self.database, self.bus, self.limit = database, bus, limit
        self.probe, self.poll_s = probe, poll_s
        self.clis = clis
        self._lock = threading.Lock()
        self._processes: dict[int, _Terminal] = {}
        self._releasing: threading.Thread | None = None

    def step(self) -> int:
        """Start queued runs while capacity allows. Returns how many started."""
        with self._lock:
            try:
                started: int = self.bus({"run_launcher": self}).handle(StartQueuedRuns(limit=self.limit))
            finally:
                self._kill_unwatched()
        return started

    def _kill_unwatched(self) -> None:
        """Kill the processes whose runs were never committed as running: the step failed, they are queued again.

        ``watch`` takes each committed run's process first, so only uncommitted ones are left here.
        """
        for run_id, process in list(self._processes.items()):
            log.warning("run %s: its start was not saved (the step failed); stopping it", run_id)
            try:
                process.kill()
            finally:
                del self._processes[run_id]

    def launch(self, task: Task) -> Launch:
        """Prepare the run's folder and start its CLI, resuming its session when it continues one.

        Raises:
            LaunchError: A CLI Charles cannot start, no tmux, ``git worktree add`` failed or git timed out, or the
                terminal did not start.
        """
        assert task.id is not None  # ruff: ignore[assert] - a queued run was loaded from the database
        template = launcher.RUN_TEMPLATES.get(task.cli or "")
        if template is None:
            raise LaunchError(f"Charles cannot start {task.cli!r}")
        if self.clis is not None and task.cli not in self.clis():
            raise LaunchError(f"{task.cli} is turned off in Charles (Integrations, CLIs)")
        if not tmux.available():  # checked at each start: tmux removed while Charles runs
            raise LaunchError(NO_TMUX.format(".".join(map(str, tmux.MIN_VERSION))))
        session_id = str(uuid.uuid4())
        if resumed := _resumes(task):
            template, session_id = launcher.RESUME_TEMPLATES[task.cli or ""], task.resume_external_id or session_id
        try:
            workdir = worktree.prepare_workdir(task.id, task.project_dir, task.worktree_path)
            launcher.prepare_folder(task.cli or "", workdir)
            argv = launcher.build_argv(
                template,
                task.prompt,
                session_id,
                task.id,
                launcher.model_args(task.cli, task.model)
                + launcher.effort_args(task.cli, task.effort)
                + launcher.allowed_tools_args(task.cli, task.allowed_tools),
            )
            # A template without the prompt (opencode resuming) has it typed into the TUI once it is ready.
            typed = None if launcher.PROMPT in template else (task.prompt, launcher.READY_MARK.get(task.cli or "", ""))
            pid = self._start(task.id, task.cli or "", argv, workdir, typed, task.max_run_minutes, resumed=resumed)
        except (OSError, InvalidOperationError, tmux.TerminalError) as exc:
            raise LaunchError(str(exc)) from exc
        return Launch(
            pid=pid,
            workdir=workdir,
            session_external_id=session_id if launcher.SESSION_ID in template else None,
        )

    def _start(  # ruff: ignore[too-many-parameters]
        self,
        run_id: int,
        cli: str,
        argv: list[str],
        workdir: str,
        typed: tuple[str, str] | None = None,
        max_run_minutes: int | None = None,
        *,
        resumed: bool = False,
    ) -> int:
        """Start the run's CLI in its tmux session; its pid."""
        started = now()
        pid = tmux.start(
            tmux.run_session_name(run_id), argv, cwd=workdir, env=launcher.run_env(cli, run_id), keep_dead=True
        )
        self._processes[run_id] = _Terminal(
            run_id, pid, self.probe, self.poll_s, started, typed, cli, max_run_minutes, resumed=resumed
        )
        return pid

    def watch(self, run_id: int, project_dir: str, launch: Launch) -> None:
        """Follow the run's terminal on a thread, then finish the run.

        When the thread cannot start, the terminal is closed (nobody would follow it) and the error raised.
        """
        process = self._processes.pop(run_id)
        try:
            self._follow(run_id, process, launch.workdir, project_dir)
        except Exception:
            process.kill()
            raise

    def _follow(self, run_id: int, process: _Terminal, workdir: str, project_dir: str) -> None:
        threading.Thread(target=self._wait, args=(run_id, process, workdir, project_dir), daemon=True).start()

    def still_running(self, pid: int, cli: str | None) -> bool:
        """Is ``pid`` alive and still that CLI's process? When it cannot tell: yes."""
        return launcher.still_running(pid, cli)

    def adopt(self, task: Task) -> bool:
        """Follow again a run whose tmux session outlived the previous Charles."""
        if task.id is None or task.pid is None or task.worktree_path is None:
            return False
        if tmux.pane(tmux.run_session_name(task.id)) is None:
            return False
        try:
            self._follow(
                task.id,
                _Terminal(
                    task.id,
                    task.pid,
                    self.probe,
                    self.poll_s,
                    as_utc(task.claimed_at or now()),
                    cli=task.cli,
                    max_run_minutes=task.max_run_minutes,
                    resumed=_resumes(task),
                ),
                task.worktree_path,
                task.project_dir,
            )
        except Exception:
            log.exception("run %s: its terminal cannot be followed again", task.id)
            return False
        return True

    def release_later(self, leftovers: list[Leftover]) -> None:
        """Remove ended runs' worktrees on a thread, one after the other, adding each note to its run's result."""
        self._releasing = threading.Thread(target=self._release, args=(leftovers,), daemon=True)
        self._releasing.start()

    def wait_released(self, timeout: float | None = None) -> None:
        """Wait for the worktrees ``release_later`` is removing (tests, and anyone who must see the notes)."""
        if self._releasing is not None:
            self._releasing.join(timeout)

    def _release(self, leftovers: list[Leftover]) -> None:
        for leftover in leftovers:  # each on its own: one that fails leaves the others to go
            try:
                note = worktree.remove_worktree(leftover.run_id, leftover.workdir, leftover.project_dir)
                if note:
                    self.bus({}).handle(NoteRun(run_id=leftover.run_id, note=note))
            except Exception:
                log.exception("run %s: cleaning up after it failed", leftover.run_id)

    def reconcile_orphans(self) -> int:
        """At startup: fail the runs a previous Charles left running; their worktrees go in the background.

        Returns how many runs failed.
        """
        orphans: int = self.bus({"run_launcher": self}).handle(ReconcileOrphans())
        return orphans

    def _wait(self, run_id: int, process: _Terminal, workdir: str, project_dir: str) -> None:
        try:
            exit_code, output = process.wait()
        except Exception:  # the run must end whatever went wrong here
            log.exception("run %s: following its terminal failed", run_id)
            exit_code, output = 1, "Charles lost track of the run's session: see its log."
        try:
            note = self._clean_up(run_id, workdir, project_dir)
        except Exception:  # the run must end whatever went wrong here
            log.exception("run %s: cleaning up failed", run_id)
            note = "Charles could not clean up after the run: see its log."
        try:
            self.bus({}).handle(FinishRun(run_id=run_id, exit_code=exit_code, output=output, note=note))
        except Exception:  # nothing was recorded: the run stays running until the next startup fails it
            log.exception("run %s: recording its end failed", run_id)

    def _clean_up(self, run_id: int, workdir: str, project_dir: str) -> str | None:
        """Remove the run's worktree unless a proposal still needs it; a note for its result.

        Decided before the run's end is recorded (``FinishRun``; its proposal gets the outcome): that never moves a
        proposal in or out of the active ones, so the answer is the same. Git runs outside any transaction.
        """
        with self.database.session() as db:
            keep = TaskRepository(db).workdir_in_use(workdir)
        return None if keep else worktree.remove_worktree(run_id, workdir, project_dir)
