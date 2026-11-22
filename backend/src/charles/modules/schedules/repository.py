"""Schedules repository."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.core.repository import AbstractRepository
from charles.database.orm.tables.schedule import schedule_table
from charles.modules.schedules.domain.model import Schedule


class ScheduleRepository(AbstractRepository[Schedule]):
    """Load and store schedules."""

    id_not_found_message = "Schedule not found"

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def _get_all(self) -> list[Schedule]:
        return list(self.session.scalars(select(Schedule).order_by(schedule_table.c.id)))

    def _get_by_id(self, entity_id: int) -> Schedule | None:
        return self.session.get(Schedule, entity_id)

    def _add(self, entity: Schedule) -> None:
        self.session.add(entity)

    def _delete(self, entity: Schedule) -> None:
        self.session.delete(entity)

    def get(self, schedule_id: int) -> Schedule:
        """The schedule (tracked).

        Raises:
            NotFoundError: No such schedule.
        """
        schedule = self.get_by_id(schedule_id)
        if schedule is None:
            raise NotFoundError(self.id_not_found_message)
        return schedule

    def flush(self) -> None:
        """Send pending changes, so a new schedule gets its id."""
        self.session.flush()

    def due(self, at: datetime) -> list[Schedule]:
        """The enabled schedules whose next time is ``at`` or earlier (tracked)."""
        query = select(Schedule).where(schedule_table.c.enabled.is_(True), schedule_table.c.next_run_at <= at)
        return [self._track(s) for s in self.session.scalars(query).all()]
