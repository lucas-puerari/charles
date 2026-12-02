"""Schedules command handlers.

Firing moves the schedule on and asks for its run (``ScheduleFired``) in one transaction: ``tasks`` queues it.
"""

from charles.core.clock import now
from charles.core.registry import command_handler
from charles.modules.schedules.domain.commands import CreateSchedule
from charles.modules.schedules.domain.commands import DeleteSchedule
from charles.modules.schedules.domain.commands import RunDueSchedules
from charles.modules.schedules.domain.commands import RunScheduleNow
from charles.modules.schedules.domain.commands import UpdateSchedule
from charles.modules.schedules.domain.model import Schedule
from charles.modules.schedules.service.unit_of_work import SchedulesUnitOfWork


@command_handler(CreateSchedule)
def create_schedule(cmd: CreateSchedule, schedules_uow: SchedulesUnitOfWork) -> int | None:
    """Create a schedule and return its id."""
    with schedules_uow:
        repository = schedules_uow.repository
        schedule = Schedule.create(
            agent_id=cmd.agent_id,
            every_minutes=cmd.every_minutes,
            daily_at=cmd.daily_at,
            enabled=cmd.enabled,
            at=now(),
            agent_exists=cmd.agent_exists,
            active_from=cmd.active_from,
            active_to=cmd.active_to,
            weekdays_only=cmd.weekdays_only,
            change_command=cmd.change_command,
            max_run_minutes=cmd.max_run_minutes,
        )
        repository.add(schedule)
        repository.flush()
        schedules_uow.commit()
        return schedule.id


@command_handler(UpdateSchedule)
def update_schedule(cmd: UpdateSchedule, schedules_uow: SchedulesUnitOfWork) -> None:
    """Replace a schedule's definition."""
    with schedules_uow:
        repository = schedules_uow.repository
        repository.get(cmd.schedule_id).define(
            agent_id=cmd.agent_id,
            every_minutes=cmd.every_minutes,
            daily_at=cmd.daily_at,
            enabled=cmd.enabled,
            at=now(),
            agent_exists=cmd.agent_exists,
            active_from=cmd.active_from,
            active_to=cmd.active_to,
            weekdays_only=cmd.weekdays_only,
            change_command=cmd.change_command,
            max_run_minutes=cmd.max_run_minutes,
        )
        schedules_uow.commit()


@command_handler(DeleteSchedule)
def delete_schedule(cmd: DeleteSchedule, schedules_uow: SchedulesUnitOfWork) -> None:
    """Delete a schedule. Past runs stay, unlinked; a run in progress is not stopped."""
    with schedules_uow:
        repository = schedules_uow.repository
        repository.delete(repository.get(cmd.schedule_id))
        schedules_uow.commit()


@command_handler(RunDueSchedules)
def run_due_schedules(cmd: RunDueSchedules, schedules_uow: SchedulesUnitOfWork) -> int:
    """Fire every schedule whose time has come, then move it on. Returns how many were due."""
    with schedules_uow:
        due = schedules_uow.repository.due(cmd.at)
        for schedule in due:
            assert schedule.id is not None  # ruff: ignore[assert] - loaded from the database
            schedule.fire(
                at=cmd.at,
                busy=schedule.id in cmd.busy,
                agent=cmd.agents.get(schedule.agent_id),
                workspace_folders=cmd.workspace_folders,
                docs_page=cmd.docs_page,
                change_key=cmd.change_keys.get(schedule.id),
                last_run_ok=schedule.id in cmd.last_run_ok,
            )
            schedule.advance(cmd.at)
        schedules_uow.commit()
        return len(due)


@command_handler(RunScheduleNow)
def run_schedule_now(cmd: RunScheduleNow, schedules_uow: SchedulesUnitOfWork) -> None:
    """Ask for a run of the schedule now; its timing does not change."""
    with schedules_uow:
        schedules_uow.repository.get(cmd.schedule_id).run_now(
            busy=cmd.busy, agent=cmd.agent, workspace_folders=cmd.workspace_folders, docs_page=cmd.docs_page
        )
        schedules_uow.commit()
