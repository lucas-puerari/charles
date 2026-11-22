"""Sessions router composition: ``/api/sessions``."""

from fastapi import APIRouter

from charles.interfaces.rest.sessions.routes import sessions

router = APIRouter()
router.include_router(sessions.router, prefix="/api/sessions", tags=["sessions"])
