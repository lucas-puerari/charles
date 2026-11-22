"""Workspace router composition: ``/api/workspace``."""

from fastapi import APIRouter

from charles.interfaces.rest.workspace.routes import workspace

router = APIRouter()
router.include_router(workspace.router, prefix="/api/workspace", tags=["workspace"])
