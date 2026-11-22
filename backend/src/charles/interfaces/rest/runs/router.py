"""Runs router composition: ``/api/runs`` (OpenAPI tag ``work``, as before the move)."""

from fastapi import APIRouter

from charles.interfaces.rest.runs.routes import runs

router = APIRouter()
router.include_router(runs.router, prefix="/api/runs", tags=["work"])
