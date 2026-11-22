"""Inbox router composition: ``/api/inbox``."""

from fastapi import APIRouter

from charles.interfaces.rest.inbox.routes import inbox

router = APIRouter()
router.include_router(inbox.router, prefix="/api/inbox", tags=["work"])
