"""Schedules read side (how their runs went is the tasks module's: ``tasks.views``)."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.agent import agent_table
from charles.database.orm.tables.schedule import schedule_table
from charles.modules.schedules.domain.model import Schedule


def list_schedules(session: Session) -> list[Schedule]:
    """All schedules, by agent then creation."""
    query = (
        select(Schedule)
        .join(agent_table, agent_table.c.id == schedule_table.c.agent_id)
        .order_by(agent_table.c.name, schedule_table.c.id)
    )
    return list(session.scalars(query))


def get_schedule(session: Session, schedule_id: int) -> Schedule:
    """A schedule by id.

    Raises:
        NotFoundError: No such schedule.
    """
    schedule = session.get(Schedule, schedule_id)
    if schedule is None:
        raise NotFoundError("Schedule not found")
    return schedule


def due(session: Session, at: datetime) -> list[Schedule]:
    """The enabled schedules whose next time is ``at`` or earlier."""
    query = select(Schedule).where(schedule_table.c.enabled.is_(True), schedule_table.c.next_run_at <= at)
    return list(session.scalars(query))
