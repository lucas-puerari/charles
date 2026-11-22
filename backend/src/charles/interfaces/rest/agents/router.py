"""Agents router composition: ``/api/agents``."""

from fastapi import APIRouter

from charles.interfaces.rest.agents.routes import agents

router = APIRouter()
router.include_router(agents.router, prefix="/api/agents", tags=["agents"])
