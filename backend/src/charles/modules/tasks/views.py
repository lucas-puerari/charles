"""Tasks read side: runs."""

from sqlalchemy import case
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.task import task_table
from charles.modules.tasks.domain.model import Task


def latest_runs_for_items(session: Session, item_ids: list[int]) -> dict[int, Task]:
    """The highest-id run for each requested item that has one."""
    if not item_ids:
        return {}
    latest = (
        select(func.max(task_table.c.id).label("id"))
        .where(task_table.c.source_item_id.in_(item_ids))
        .group_by(task_table.c.source_item_id)
        .subquery()
    )
    runs = session.scalars(select(Task).join(latest, task_table.c.id == latest.c.id))
    return {run.source_item_id: run for run in runs if run.source_item_id is not None}


def get_run(session: Session, run_id: int) -> Task:
    """A run by id.

    Raises:
        NotFoundError: No such run.
    """
    run = session.get(Task, run_id)
    if run is None:
        raise NotFoundError("Run not found")
    return run


def last_run_of_schedule(session: Session, schedule_id: int) -> Task | None:
    """The schedule's latest run, if any."""
    query = select(Task).where(task_table.c.schedule_id == schedule_id).order_by(task_table.c.id.desc()).limit(1)
    return session.scalar(query)


def run_counts_of_schedule(session: Session, schedule_id: int) -> tuple[int, int]:
    """``(runs, failed runs)`` of the schedule."""
    failed = func.coalesce(func.sum(case((task_table.c.status == "failed", 1), else_=0)), 0)
    query = select(func.count(task_table.c.id), failed).where(task_table.c.schedule_id == schedule_id)
    runs, failures = session.execute(query).one()
    return int(runs), int(failures)


def busy_schedules(session: Session) -> frozenset[int]:
    """The schedules with a run queued or running."""
    query = select(task_table.c.schedule_id).where(
        task_table.c.schedule_id.is_not(None), task_table.c.status.in_(("queued", "running"))
    )
    return frozenset(session.scalars(query))


def find_run(session: Session, run_id: int) -> Task | None:
    """The run, if it still exists."""
    return session.get(Task, run_id)
