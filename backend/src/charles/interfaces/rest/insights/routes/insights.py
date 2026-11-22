"""Usage insights: where tokens go, by day, project, CLI and session."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Query

from charles.app.dependencies import DatabaseDep
from charles.interfaces.rest.insights.schemas.insights import Insights
from charles.modules.sessions import views

router = APIRouter()


@router.get("")
def insights(database: DatabaseDep, days: Annotated[int, Query(ge=1, le=366)] = 30) -> Insights:
    """Usage overview for the last ``days`` days (local dates)."""
    with database.session() as session:
        return Insights.model_validate(views.insights(session, days))
