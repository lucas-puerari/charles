"""Profile router composition: ``/api/profile``."""

from fastapi import APIRouter

from charles.interfaces.rest.profile.routes import profile

router = APIRouter()
router.include_router(profile.router, prefix="/api/profile", tags=["profile"])
