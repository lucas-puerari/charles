"""Schedules routes: an agent run across the workspace every N minutes or daily. The worker queues the runs."""

from fastapi import APIRouter
from fastapi import Response
from fastapi import status
from sqlalchemy.orm import Session

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.app.schedules import run_schedule_now
from charles.core.exceptions import NotFoundError
from charles.interfaces.rest.runs.schemas.run import run_out
from charles.interfaces.rest.schedules.schemas.schedule import ScheduleIn
from charles.interfaces.rest.schedules.schemas.schedule import ScheduleOut
from charles.modules.agents import views as agent_views
from charles.modules.schedules import views
from charles.modules.schedules.domain.commands import CreateSchedule
from charles.modules.schedules.domain.commands import DeleteSchedule
from charles.modules.schedules.domain.commands import UpdateSchedule
from charles.modules.schedules.domain.model import Schedule
from charles.modules.tasks import views as task_views

router = APIRouter()

_COMPUTED = {"agent_name", "last_run", "runs", "failed_runs"}


def _out(session: Session, schedule: Schedule) -> ScheduleOut:
    assert schedule.id is not None  # ruff: ignore[assert] - stored schedules have an id
    last = task_views.last_run_of_schedule(session, schedule.id)
    runs, failed = task_views.run_counts_of_schedule(session, schedule.id)
    fields = {k: getattr(schedule, k) for k in ScheduleOut.model_fields if k not in _COMPUTED}
    return ScheduleOut(
        **fields,
        runs=runs,
        failed_runs=failed,
        agent_name=agent_views.get_agent(session, schedule.agent_id).name,
        last_run=run_out(last) if last else None,
    )


def _read(database: DatabaseDep, schedule_id: int) -> ScheduleOut:
    with database.session() as session:
        return _out(session, views.get_schedule(session, schedule_id))


def _agent_exists(database: DatabaseDep, agent_id: int) -> bool:
    """Whether the agent is there: the schedules module checks it without reading agents."""
    with database.session() as session:
        try:
            agent_views.get_agent(session, agent_id)
        except NotFoundError:
            return False
    return True


@router.get("")
def list_schedules(database: DatabaseDep) -> list[ScheduleOut]:
    """All schedules, by agent then creation."""
    with database.session() as session:
        return [_out(session, s) for s in views.list_schedules(session)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_schedule(body: ScheduleIn, bus: MessageBusDep, database: DatabaseDep) -> ScheduleOut:
    """Create a schedule; its first run is at its first time, not now."""
    schedule_id = bus.handle(
        CreateSchedule(
            agent_id=body.agent_id,
            agent_exists=_agent_exists(database, body.agent_id),
            every_minutes=body.every_minutes,
            daily_at=body.daily_at,
            enabled=body.enabled,
            active_from=body.active_from,
            active_to=body.active_to,
            weekdays_only=body.weekdays_only,
            change_command=body.change_command,
            max_run_minutes=body.max_run_minutes,
        )
    )
    return _read(database, schedule_id)


@router.put("/{schedule_id}")
def update_schedule(schedule_id: int, body: ScheduleIn, bus: MessageBusDep, database: DatabaseDep) -> ScheduleOut:
    """Replace a schedule's definition."""
    bus.handle(
        UpdateSchedule(
            schedule_id=schedule_id,
            agent_id=body.agent_id,
            agent_exists=_agent_exists(database, body.agent_id),
            every_minutes=body.every_minutes,
            daily_at=body.daily_at,
            enabled=body.enabled,
            active_from=body.active_from,
            active_to=body.active_to,
            weekdays_only=body.weekdays_only,
            change_command=body.change_command,
            max_run_minutes=body.max_run_minutes,
        )
    )
    return _read(database, schedule_id)


@router.post("/{schedule_id}/run")
def run_schedule(schedule_id: int, bus: MessageBusDep, database: DatabaseDep) -> ScheduleOut:
    """Queue a run of the schedule now, paused or not; its next time stays. 409 while a run of it is active."""
    run_schedule_now(database, bus, schedule_id)
    return _read(database, schedule_id)


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(schedule_id: int, bus: MessageBusDep) -> Response:
    """Delete a schedule. Past runs stay, unlinked; a run in progress is not stopped."""
    bus.handle(DeleteSchedule(schedule_id=schedule_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
