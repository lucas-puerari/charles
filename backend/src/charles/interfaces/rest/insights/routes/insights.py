"""Insights: where tokens go, how runs went, how the inbox and decisions moved, over a period of local days.

The period is the last ``days`` days, or the days ``from`` to ``to`` (both included).

Trajectories are read from the runs' conversations now and never stored, so they have their own route: the overview
stays a few database queries.
"""

from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter
from fastapi import Query

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import SettingsDep
from charles.app.projects import main_project_of
from charles.app.runs import enabled_clis
from charles.core.exceptions import DomainValidationError
from charles.interfaces.rest.insights.schemas.insights import Insights
from charles.interfaces.rest.insights.schemas.insights import TrajectoriesOut
from charles.modules.inbox import views as inbox_views
from charles.modules.proposals import views as proposal_views
from charles.modules.sessions import trajectory
from charles.modules.sessions import views
from charles.modules.sessions.service import archive
from charles.modules.sessions.service.ingest import conversation
from charles.modules.tasks import views as task_views

router = APIRouter()


MAX_DAYS = 366


def period_start(day: date) -> datetime:
    """The UTC moment the local ``day`` starts (local midnight), as the usage per day counts days."""
    return datetime.combine(day, time()).astimezone().astimezone(UTC)


def period(days: int, start: date | None, end: date | None, today: date) -> tuple[date, date]:
    """The local days a request asks for: ``start`` to ``end`` when it names them, else the last ``days``.

    Raises ``DomainValidationError`` for half a range, a range that ends before it starts, or one over ``MAX_DAYS``.
    """
    if start is None and end is None:
        return today - timedelta(days=days - 1), today
    if start is None or end is None:
        raise DomainValidationError("A period needs both its first day (from) and its last (to)")
    if end < start:
        raise DomainValidationError("A period cannot end before it starts")
    if (end - start).days + 1 > MAX_DAYS:
        raise DomainValidationError(f"A period spans at most {MAX_DAYS} days")
    return start, end


Days = Annotated[int, Query(ge=1, le=MAX_DAYS)]
From = Annotated[date | None, Query(alias="from")]
To = Annotated[date | None, Query(alias="to")]


@router.get("")
def insights(database: DatabaseDep, days: Days = 30, start: From = None, end: To = None) -> Insights:
    """Overview of the period: the last ``days`` days (today included), or ``from`` to ``to``."""
    first, last = period(days, start, end, date.today())  # ruff: ignore[call-date-today] - local days
    since, until = period_start(first), period_start(last + timedelta(days=1))
    with database.session() as session:
        # Per project: main checkouts only, a worktree's cost counting for its main checkout.
        report = views.insights(session, first, last, project_of=main_project_of)
        return Insights.model_validate(
            {
                **report.__dict__,
                "runs": task_views.run_insights(session, since, until),
                "inbox": inbox_views.inbox_insights(session, since, until),
                "decisions": proposal_views.decision_insights(session, since, until),
            }
        )


@router.get("/trajectories")
def trajectories(
    database: DatabaseDep, settings: SettingsDep, days: Days = 30, start: From = None, end: To = None
) -> TrajectoriesOut:
    """Step patterns of the runs of the period that ended; runs of a CLI turned off are not read."""
    first, last = period(days, start, end, date.today())  # ruff: ignore[call-date-today] - local days
    with database.session() as session:
        runs = task_views.finished_runs(session, period_start(first), period_start(last + timedelta(days=1)))
    enabled = enabled_clis(database)
    traced: list[trajectory.TracedRun] = []
    unreadable = 0
    for run in runs:
        if run.cli not in enabled:
            unreadable += 1
            continue
        try:
            archived = archive.Source(database, run.session_id)
            steps = trajectory.load(run.cli, run.source_path, run.external_id, settings.opencode_db, archived)
        except conversation.UnavailableError:
            unreadable += 1
            continue
        traced.append(
            trajectory.TracedRun(
                id=run.id,
                title=run.title,
                agent=run.agent,
                status=run.status,
                finished_at=run.finished_at,
                seconds=run.seconds,
                session_id=run.session_id,
                steps=steps,
            )
        )
    return TrajectoriesOut.model_validate(trajectory.summarize(traced, unreadable=unreadable))
