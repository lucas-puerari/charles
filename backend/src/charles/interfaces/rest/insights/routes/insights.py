"""Insights: where tokens go, how runs went, how the inbox and decisions moved, over the last days.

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


def period_start(days: int, today: date) -> datetime:
    """The UTC moment the period starts: local midnight ``days - 1`` days before ``today``, as the usage per day."""
    return datetime.combine(today - timedelta(days=days - 1), time()).astimezone().astimezone(UTC)


@router.get("")
def insights(database: DatabaseDep, days: Annotated[int, Query(ge=1, le=366)] = 30) -> Insights:
    """Overview of the last ``days`` days (local dates, today included)."""
    since = period_start(days, date.today())  # ruff: ignore[call-date-today] - local days, as the usage per day
    with database.session() as session:
        # Per project: main checkouts only, a worktree's cost counting for its main checkout.
        report = views.insights(session, days, project_of=main_project_of)
        return Insights.model_validate(
            {
                **report.__dict__,
                "runs": task_views.run_insights(session, since),
                "inbox": inbox_views.inbox_insights(session, since),
                "decisions": proposal_views.decision_insights(session, since),
            }
        )


@router.get("/trajectories")
def trajectories(
    database: DatabaseDep, settings: SettingsDep, days: Annotated[int, Query(ge=1, le=366)] = 30
) -> TrajectoriesOut:
    """Step patterns of the runs that ended in the last ``days`` days; runs of a CLI turned off are not read."""
    since = period_start(days, date.today())  # ruff: ignore[call-date-today] - local days, as the usage per day
    with database.session() as session:
        runs = task_views.finished_runs(session, since)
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
