"""Projects router composition: ``/api/projects``."""

from fastapi import APIRouter

from charles.interfaces.rest.projects.routes import projects

router = APIRouter()
router.include_router(projects.router, prefix="/api/projects", tags=["projects"])
