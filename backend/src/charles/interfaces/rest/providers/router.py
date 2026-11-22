"""Providers router composition: ``/api/providers``."""

from fastapi import APIRouter

from charles.interfaces.rest.providers.routes import providers

router = APIRouter()
router.include_router(providers.router, prefix="/api/providers", tags=["providers"])
