"""Git router composition: ``/api/git``."""

from fastapi import APIRouter

from charles.interfaces.rest.git.routes import git

router = APIRouter()
router.include_router(git.router, prefix="/api/git", tags=["git"])
