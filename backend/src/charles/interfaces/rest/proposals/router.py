"""Proposals router composition: ``/api/proposals``."""

from fastapi import APIRouter

from charles.interfaces.rest.proposals.routes import proposals

router = APIRouter()
router.include_router(proposals.router, prefix="/api/proposals", tags=["proposals"])
