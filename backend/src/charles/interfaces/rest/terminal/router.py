"""Terminal router composition: ``/api/terminal``."""

from fastapi import APIRouter

from charles.interfaces.rest.terminal.routes import terminal

router = APIRouter()
router.include_router(terminal.router, prefix="/api/terminal", tags=["terminal"])
