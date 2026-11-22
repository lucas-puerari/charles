"""Schedules unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.schedules.domain.model import Schedule
from charles.modules.schedules.repository import ScheduleRepository


class SchedulesUnitOfWork(GenericSqlAlchemyUnitOfWork[Schedule, ScheduleRepository]):
    """A transaction over the schedules (and the runs they queue)."""

    repository_class = ScheduleRepository
