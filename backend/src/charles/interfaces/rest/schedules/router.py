"""Schedules router composition: ``/api/schedules``."""

from fastapi import APIRouter

from charles.interfaces.rest.schedules.routes import schedules

router = APIRouter()
router.include_router(schedules.router, prefix="/api/schedules", tags=["schedules"])
