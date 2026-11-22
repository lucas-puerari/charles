"""Tasks unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.repository import TaskRepository


class TasksUnitOfWork(GenericSqlAlchemyUnitOfWork[Task, TaskRepository]):
    """A transaction over the runs."""

    repository_class = TaskRepository
