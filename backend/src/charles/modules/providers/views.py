"""Provider read side."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.provider import provider_table
from charles.modules.providers.domain.catalog import BY_KIND
from charles.modules.providers.domain.catalog import run_tools
from charles.modules.providers.domain.model import Provider


def list_providers(session: Session) -> list[Provider]:
    """Every provider row."""
    return list(session.scalars(select(Provider)))


def find_provider(session: Session, kind: str) -> Provider | None:
    """The provider of this kind, or ``None``."""
    return session.scalar(select(Provider).where(provider_table.c.kind == kind))


def get_provider(session: Session, kind: str) -> Provider:
    """The provider of this catalog kind.

    Raises:
        NotFoundError: Not a catalog kind, or no row for it.
    """
    provider = find_provider(session, kind) if kind in BY_KIND else None
    if provider is None:
        raise NotFoundError("Provider not found")
    return provider


def active_run_tools(session: Session) -> tuple[str, ...]:
    """The permission rules agent runs need for the providers turned on and ready."""
    return run_tools(p.kind for p in list_providers(session) if p.is_active())


def provider_by_id(session: Session, provider_id: int) -> Provider | None:
    """The provider with this id, or ``None``."""
    return session.get(Provider, provider_id)
