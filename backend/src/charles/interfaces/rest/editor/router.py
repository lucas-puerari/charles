"""Editor router composition: ``/api/editor``."""

from fastapi import APIRouter

from charles.interfaces.rest.editor.routes import editor

router = APIRouter()
router.include_router(editor.router, prefix="/api/editor", tags=["editor"])
