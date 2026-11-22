"""External providers, grouped by category. Each is active only when its CLI is installed and logged in."""

from typing import Any

from fastapi import APIRouter
from fastapi import Request
from sqlalchemy.orm import Session

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.app.settings import Settings
from charles.app.sync import refresh_status
from charles.app.sync import sync_provider
from charles.database.engine import Database
from charles.integrations import ratelimit
from charles.integrations.base import Detector
from charles.integrations.base import Factory
from charles.integrations.notion import client as notion
from charles.interfaces.rest.providers.schemas.providers import Category
from charles.interfaces.rest.providers.schemas.providers import CliStatus
from charles.interfaces.rest.providers.schemas.providers import ItemKindOut
from charles.interfaces.rest.providers.schemas.providers import ProviderOut
from charles.interfaces.rest.providers.schemas.providers import ProviderPatch
from charles.modules.inbox import views as inbox_views
from charles.modules.providers import views
from charles.modules.providers.domain.catalog import BY_KIND
from charles.modules.providers.domain.catalog import CATALOG
from charles.modules.providers.domain.catalog import CATEGORIES
from charles.modules.providers.domain.catalog import ITEM_KINDS
from charles.modules.providers.domain.commands import ConfigureProvider
from charles.modules.providers.domain.commands import SwitchProvider
from charles.modules.providers.domain.model import Provider

router = APIRouter()


def _detector(request: Request) -> Detector:
    detector: Detector = request.app.state.detector
    return detector


def _factory(request: Request) -> Factory:
    factory: Factory = request.app.state.integration_factory
    return factory


def _out(session: Session, provider: Provider) -> ProviderOut:
    spec = BY_KIND[provider.kind]
    bucket = spec.bucket
    rate_limit, rate_used = ratelimit.limiter().usage(bucket)
    return ProviderOut(
        kind=provider.kind,
        name=spec.name,
        category=spec.category,
        cli=spec.cli,
        description=spec.description,
        install_hint=spec.install_hint,
        login_hint=spec.login_hint,
        cli_status=CliStatus.model_validate(provider.status or {}),
        config=provider.config,
        config_problem=provider.config_problem(),
        enabled=provider.enabled,
        active=provider.is_active(),
        poll_seconds=provider.poll_seconds,
        last_sync_at=provider.last_sync_at,
        last_error=provider.last_error,
        open_items=inbox_views.open_count(session, provider.id),
        rate_limit=rate_limit,
        rate_used=rate_used,
        rate_env=Settings.rate_limit_env(bucket),
        brand=spec.brand,
        workspace=provider.workspace(),
    )


def _card(database: Database, kind: str) -> ProviderOut:
    with database.session() as session:
        return _out(session, views.get_provider(session, kind))


@router.get("")
def list_providers(database: DatabaseDep) -> list[Category]:
    """Every supported provider, grouped by category."""
    with database.session() as session:
        rows = {p.kind: p for p in views.list_providers(session)}
        return [
            Category(
                key=key,
                label=label,
                providers=[_out(session, rows[s.kind]) for s in CATALOG if s.category == key and s.kind in rows],
            )
            for key, label in CATEGORIES.items()
        ]


@router.get("/item-kinds")
def item_kinds() -> list[ItemKindOut]:
    """The kinds of inbox items the providers report, most urgent first (a prompt can start sessions from one)."""
    return [
        ItemKindOut(key=k.key, label=k.label, session_label=k.session_label)
        for k in sorted(ITEM_KINDS.values(), key=lambda k: (k.urgency, k.label))
    ]


@router.post("/{kind}/check")
def check(kind: str, request: Request, database: DatabaseDep, bus: MessageBusDep) -> ProviderOut:
    """Re-check that the CLI is installed and logged in."""
    with database.session() as session:
        views.get_provider(session, kind)
    refresh_status(database, bus, kind, _detector(request))
    return _card(database, kind)


@router.patch("/{kind}")
def update(kind: str, body: ProviderPatch, request: Request, database: DatabaseDep, bus: MessageBusDep) -> ProviderOut:
    """Change settings, or turn the provider on (only when its CLI is ready)."""
    # The settings are saved first: they stay saved when the provider cannot be turned on yet.
    host_changed = bus.handle(ConfigureProvider(kind=kind, config=body.config, poll_seconds=body.poll_seconds))
    if host_changed:
        refresh_status(database, bus, kind, _detector(request))
    if body.enabled is not None:
        bus.handle(SwitchProvider(kind=kind, enabled=body.enabled))
    if body.enabled is True:
        sync_provider(database, bus, kind, _factory(request))
    return _card(database, kind)


@router.post("/{kind}/sync")
def sync_now(kind: str, request: Request, database: DatabaseDep, bus: MessageBusDep) -> ProviderOut:
    """Poll now instead of waiting for the interval."""
    with database.session() as session:
        views.get_provider(session, kind)
    sync_provider(database, bus, kind, _factory(request))
    return _card(database, kind)


@router.get("/notion/sources")
def notion_sources() -> list[dict[str, str]]:
    """Notion databases the ``ntn`` login can read (to pick the task database)."""
    with ratelimit.for_provider("notion_tasks"):
        return notion.list_sources()


@router.get("/notion/pages")
def notion_pages(q: str = "") -> list[dict[str, str]]:
    """Notion pages matching ``q`` (to pick the root page of the documentation)."""
    with ratelimit.for_provider("notion_docs"):
        return notion.search_pages(q)


@router.get("/notion/sources/{source_id}")
def notion_source(source_id: str) -> list[dict[str, Any]]:
    """Status, select and people properties of a Notion database (to pick statuses and assignee)."""
    with ratelimit.for_provider("notion_tasks"):
        return notion.source_schema(source_id)
