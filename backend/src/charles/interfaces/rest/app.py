"""FastAPI application: the platform, single source of truth."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi import Request
from fastapi import Response
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from charles import __version__
from charles.app.bootstrap import bootstrap
from charles.app.settings import Settings
from charles.app.worker import Worker
from charles.core.exceptions import BaseError
from charles.database.engine import Database
from charles.database.orm.mappers import start_mappers
from charles.integrations import ratelimit
from charles.integrations.agent_cli.models import ModelCatalog
from charles.integrations.base import Detector
from charles.integrations.base import Factory
from charles.integrations.detect import default_factory
from charles.integrations.detect import detect
from charles.interfaces.rest.agents.router import router as agents_router
from charles.interfaces.rest.editor.router import router as editor_router
from charles.interfaces.rest.git.router import router as git_router
from charles.interfaces.rest.inbox.router import router as inbox_router
from charles.interfaces.rest.insights.router import router as insights_router
from charles.interfaces.rest.profile.router import router as profile_router
from charles.interfaces.rest.projects.router import router as projects_router
from charles.interfaces.rest.prompts.router import router as prompts_router
from charles.interfaces.rest.proposals.router import router as proposals_router
from charles.interfaces.rest.providers.router import router as providers_router
from charles.interfaces.rest.runs.router import router as runs_router
from charles.interfaces.rest.schedules.router import router as schedules_router
from charles.interfaces.rest.security import allowed_hosts
from charles.interfaces.rest.security import check_bind
from charles.interfaces.rest.security import load_or_create_token
from charles.interfaces.rest.security import make_guard
from charles.interfaces.rest.security import server_origins
from charles.interfaces.rest.sessions.router import router as sessions_router
from charles.interfaces.rest.terminal.router import router as terminal_router
from charles.interfaces.rest.workspace.router import router as workspace_router
from charles.modules.providers.domain import catalog
from charles.modules.providers.domain.commands import RegisterCatalogProviders

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"

_ERROR_STATUS = {
    "DOMAIN_VALIDATION_ERROR": 400,
    "PROVIDER_AUTH": 400,
    "NOT_AUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "INVALID_OPERATION": 409,
    "RATE_LIMITED": 429,
    "PROVIDER_ERROR": 502,
}


def on_base_error(_request: Request, exc: Exception) -> JSONResponse:
    """Map application errors to their status via the stable ``code``."""
    assert isinstance(exc, BaseError)  # ruff: ignore[assert] - registered for BaseError only
    return JSONResponse({"detail": exc.message, "code": exc.code}, status_code=_ERROR_STATUS.get(exc.code, 500))


def on_db_error(_request: Request, exc: Exception) -> JSONResponse:
    """SQLite locked or unavailable."""
    log.error("database unavailable: %s", exc)
    return JSONResponse({"detail": "Database unavailable", "code": "DATABASE_UNAVAILABLE"}, status_code=503)


def health() -> dict[str, str]:
    """Liveness probe (no token needed)."""
    return {"status": "ok", "version": __version__}


def dev_session() -> Response:
    """Give the development proxy a response on which the guard can set its session cookie."""
    return Response(status_code=200)


def serve_ui(path: str) -> FileResponse | JSONResponse:
    """Serve the exported frontend; unknown routes fall back to its index."""
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found", "code": "NOT_FOUND"}, status_code=404)
    root = STATIC_DIR.resolve()
    for candidate in (root / path, root / f"{path}.html", root / path / "index.html"):
        resolved = candidate.resolve()
        if resolved.is_relative_to(root) and resolved.is_file():
            return FileResponse(resolved)
    index = root / "index.html"
    if index.is_file():
        return FileResponse(index)
    return JSONResponse({"detail": "UI not built: run `make frontend`", "code": "NOT_FOUND"}, status_code=404)


def create_app(
    settings: Settings,
    database: Database | None = None,
    *,
    run_worker: bool = True,
    integration_factory: Factory = default_factory,
    detector: Detector = detect,
) -> FastAPI:
    """Build the app. Tests pass ``run_worker=False`` and fake provider clients.

    Raises ``RemoteBindError`` for a non-loopback ``settings.host`` without ``allow_remote``.
    """
    check_bind(settings.host, allow_remote=settings.allow_remote)
    ratelimit.configure(ratelimit.RateLimiter(settings.rate_limits(), bucket_of=catalog.bucket_of))
    start_mappers()
    db = database or Database(settings.db_path)
    bootstrap(db).handle(RegisterCatalogProviders())
    worker = Worker(settings, db, integration_factory, detector) if run_worker else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        if worker:
            worker.start()
        try:
            yield
        finally:
            if worker:
                worker.stop()
            db.dispose()

    app = FastAPI(title="Charles", version=__version__, lifespan=lifespan)
    app.state.database = db
    app.state.settings = settings
    app.state.integration_factory = integration_factory
    app.state.detector = detector
    app.state.model_catalog = ModelCatalog()
    token = load_or_create_token(settings.token_path)
    app.middleware("http")(make_guard(token, allowed_hosts(settings.port), server_origins(settings.port)))
    app.add_exception_handler(BaseError, on_base_error)
    app.add_exception_handler(OperationalError, on_db_error)
    app.get("/api/health")(health)
    # The Next dev proxy needs a successful non-API response to receive the local session cookie,
    # even when the production UI has not been built into the backend package yet.
    app.get("/charles-session", include_in_schema=False)(dev_session)
    app.include_router(sessions_router)
    app.include_router(insights_router)
    app.include_router(providers_router)
    app.include_router(inbox_router)
    app.include_router(runs_router)
    app.include_router(prompts_router)
    app.include_router(proposals_router)
    app.include_router(profile_router)
    app.include_router(agents_router)
    app.include_router(schedules_router)
    app.include_router(workspace_router)
    app.include_router(projects_router)
    app.include_router(terminal_router)
    app.include_router(git_router)
    app.include_router(editor_router)
    app.get("/{path:path}", include_in_schema=False, response_model=None)(serve_ui)
    return app
