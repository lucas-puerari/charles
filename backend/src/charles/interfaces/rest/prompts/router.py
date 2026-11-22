"""Prompts router composition: ``/api/prompts``."""

from fastapi import APIRouter

from charles.interfaces.rest.prompts.routes import prompts

router = APIRouter()
router.include_router(prompts.router, prefix="/api/prompts", tags=["prompts"])
