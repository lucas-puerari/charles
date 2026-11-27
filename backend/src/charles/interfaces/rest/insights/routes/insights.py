"""Insights: where tokens go, how runs went, how the inbox and decisions moved, over the last days."""

from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter
from fastapi import Query

from charles.app.dependencies import DatabaseDep
from charles.interfaces.rest.insights.schemas.insights import Insights
from charles.modules.inbox import views as inbox_views
from charles.modules.proposals import views as proposal_views
from charles.modules.sessions import views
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
        report = views.insights(session, days)
        return Insights.model_validate(
            {
                **report.__dict__,
                "runs": task_views.run_insights(session, since),
                "inbox": inbox_views.inbox_insights(session, since),
                "decisions": proposal_views.decision_insights(session, since),
            }
        )
