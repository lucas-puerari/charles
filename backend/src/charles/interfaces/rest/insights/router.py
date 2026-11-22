"""Insights router composition: ``/api/insights``."""

from fastapi import APIRouter

from charles.interfaces.rest.insights.routes import insights

router = APIRouter()
router.include_router(insights.router, prefix="/api/insights", tags=["insights"])
