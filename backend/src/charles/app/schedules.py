"""Firing the schedules that are due.

What their runs start from, read from the agents, prompts, tasks, workspace and providers modules, goes in the
``RunDueSchedules`` the schedules module handles; ``tasks`` queues each run from the ``ScheduleFired`` it raises.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from charles.app.runs import run_context
from charles.core.clock import now
from charles.core.exceptions import NotFoundError
from charles.core.messagebus import MessageBus
from charles.database.engine import Database
from charles.modules.agents import views as agent_views
from charles.modules.prompts import views as prompt_views
from charles.modules.schedules import views as schedule_views
from charles.modules.schedules.domain.commands import RunDueSchedules
from charles.modules.schedules.domain.commands import RunScheduleNow
from charles.modules.schedules.domain.model import AgentRun
from charles.modules.tasks import views as task_views


def agent_run(session: Session, agent_id: int) -> AgentRun | None:
    """What a run of the agent starts from: its definition, its current prompt and that prompt's version."""
    try:
        agent = agent_views.get_agent(session, agent_id)
    except NotFoundError:
        return None
    prompt_id, prompt_version = prompt_views.attribution(session, agent_id=agent_id, source_item_id=None)
    return AgentRun(
        agent_id=agent_id,
        name=agent.name,
        cli=agent.cli,
        model=agent.model,
        effort=agent.effort,
        allowed_tools=tuple(agent.allowed_tools),
        prompt=prompt_views.get_prompt(session, agent.prompt_id).body,
        prompt_id=prompt_id,
        prompt_version=prompt_version,
    )


def run_due_schedules(database: Database, bus: MessageBus, at: datetime | None = None) -> int:
    """Fire every schedule due at ``at`` (default: now); returns how many were due."""
    at = at or now()
    with database.session() as session:
        agent_ids = {s.agent_id for s in schedule_views.due(session, at)}
        agents = {a: run for a in agent_ids if (run := agent_run(session, a)) is not None}
        busy = task_views.busy_schedules(session)
        context = run_context(session)
    return int(
        bus.handle(
            RunDueSchedules(
                at=at,
                busy=busy,
                agents=agents,
                workspace_folders=context.workspace_folders,
                docs_page=context.docs_page,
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
