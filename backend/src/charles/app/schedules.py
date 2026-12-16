"""Firing the schedules that are due.

What their runs start from, read from the agents, prompts, tasks, workspace and providers modules, goes in the
``RunDueSchedules`` the schedules module handles; ``tasks`` queues each run from the ``ScheduleFired`` it raises.

A schedule with a change command has it run here, outside any transaction, in the first workspace folder: the
fingerprint of what it prints goes in the command, and the schedule decides whether that time is skipped.
"""

from collections.abc import Iterable
from datetime import datetime
import hashlib
import logging
import subprocess  # ruff: ignore[suspicious-subprocess-import]

from sqlalchemy.orm import Session

from charles.app.runs import run_context
from charles.core.clock import now
from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import NotFoundError
from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.modules.agents import views as agent_views
from charles.modules.prompts import views as prompt_views
from charles.modules.schedules import views as schedule_views
from charles.modules.schedules.domain.commands import RunDueSchedules
from charles.modules.schedules.domain.commands import RunScheduleNow
from charles.modules.schedules.domain.model import AgentRun
from charles.modules.schedules.domain.model import Schedule
from charles.modules.tasks import views as task_views

log = logging.getLogger(__name__)

CHANGE_TIMEOUT = 60


def agent_run(session: Session, agent_id: int) -> AgentRun | None:
    """What a run of the agent starts from: its definition, its current prompt (includes expanded) and its version.

    ``None`` when the agent is gone, or its prompt's includes do not expand (logged: saving a prompt checks
    them, so only a change made outside Charles gets here).
    """
    try:
        agent = agent_views.get_agent(session, agent_id)
    except NotFoundError:
        return None
    try:
        body = prompt_views.expand_includes(session, prompt_views.get_prompt(session, agent.prompt_id).body)
    except DomainValidationError as exc:
        log.error("agent %s: its prompt cannot be expanded: %s", agent_id, exc.message)  # ruff: ignore[logging-error-instead-of-exception] - an expected refusal, no traceback
        return None
    prompt_id, prompt_version = prompt_views.attribution(session, agent_id=agent_id, source_item_id=None)
    return AgentRun(
        agent_id=agent_id,
        name=agent.name,
        cli=agent.cli,
        model=agent.model,
        effort=agent.effort,
        allowed_tools=tuple(agent.allowed_tools),
        prompt=body,
        prompt_id=prompt_id,
        prompt_version=prompt_version,
    )


def change_key(schedule_id: int, command: str, cwd: str) -> str | None:
    """sha256 (hex) of what ``command`` prints, run with ``/bin/sh -c`` in ``cwd``.

    ``None`` (unknown, so the run happens) when it cannot start, exits with an error, takes more than
    ``CHANGE_TIMEOUT`` seconds or prints nothing; logged, since the schedule then runs every time.
    """
    try:
        # Bytes, not text: any output fingerprints. A closed stdin: some CLIs wait for a body on an open pipe.
        proc = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the user's own command
            ["/bin/sh", "-c", command], cwd=cwd, input=b"", capture_output=True, timeout=CHANGE_TIMEOUT, check=False
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        log.warning("schedule %s: its change check could not run (%s), so it runs", schedule_id, exc)
        return None
    if proc.returncode != 0:
        detail = proc.stderr.decode(errors="replace").strip().splitlines()
        log.warning(
            "schedule %s: its change check failed (exit code %s%s), so it runs",
            schedule_id,
            proc.returncode,
            f": {detail[-1][:300]}" if detail else "",
        )
        return None
    if not proc.stdout.strip():
        log.warning("schedule %s: its change check printed nothing, so it runs", schedule_id)
        return None
    return hashlib.sha256(proc.stdout).hexdigest()


def _ended_well(session: Session, schedule_id: int) -> bool:
    """Whether the schedule's last run is done (none, or one that failed, is not)."""
    last = task_views.last_run_of_schedule(session, schedule_id)
    return last is not None and last.status == "done"


def _to_check(due: Iterable[Schedule], busy: frozenset[int], agents: Iterable[int]) -> dict[int, str]:
    """The change command of each due schedule that could run: none for one busy or whose agent is gone."""
    return {
        s.id: s.change_command
        for s in due
        if s.id is not None and s.change_command and s.id not in busy and s.agent_id in agents
    }


def run_due_schedules(database: Database, bus: MessageBus, at: datetime | None = None) -> int:
    """Fire every schedule due at ``at`` (default: now); returns how many were due.

    The change commands run once the reads are done, never inside a session (one can take a minute).
    """
    at = at or now()
    with database.session() as session:
        due = schedule_views.due(session, at)
        agents = {a: run for a in {s.agent_id for s in due} if (run := agent_run(session, a)) is not None}
        busy = task_views.busy_schedules(session)
        context = run_context(session)
        checks = _to_check(due, busy, agents) if context.workspace_folders else {}
        last_run_ok = frozenset(sid for sid in checks if _ended_well(session, sid))
    change_keys = {sid: change_key(sid, command, context.workspace_folders[0]) for sid, command in checks.items()}
    return int(
        bus.handle(
            RunDueSchedules(
                at=at,
                busy=busy,
                agents=agents,
                workspace_folders=context.workspace_folders,
                docs_page=context.docs_page,
                change_keys=change_keys,
                last_run_ok=last_run_ok,
            )
        )
    )


def run_schedule_now(database: Database, bus: MessageBus, schedule_id: int) -> None:
    """Queue a run of the schedule now, read as a due one would be; its next time stays.

    No such schedule is a ``NotFoundError``; ``Schedule.run_now`` says why else it cannot run.
    """
    with database.session() as session:
        schedule = schedule_views.get_schedule(session, schedule_id)
        agent = agent_run(session, schedule.agent_id)
        busy = schedule_id in task_views.busy_schedules(session)
        context = run_context(session)
    bus.handle(
        RunScheduleNow(
            schedule_id=schedule_id,
            busy=busy,
            agent=agent,
            workspace_folders=context.workspace_folders,
            docs_page=context.docs_page,
        )
    )
