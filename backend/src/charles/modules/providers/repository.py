"""Provider repository: one row per catalog provider, found by its ``kind``."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.repository import AbstractRepository
from charles.database.orm.tables.provider import provider_table
from charles.modules.providers.domain.model import Provider


class ProviderRepository(AbstractRepository[Provider]):
    """Load and store providers."""

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def _get_all(self) -> list[Provider]:
        return list(self.session.scalars(select(Provider)))

    def _get_by_id(self, entity_id: int) -> Provider | None:
        return self.session.get(Provider, entity_id)

    def _add(self, entity: Provider) -> None:
        self.session.add(entity)

    def _delete(self, entity: Provider) -> None:
        self.session.delete(entity)

    def get_by_kind(self, kind: str) -> Provider | None:
        """The provider of this kind (tracked), or ``None``."""
        provider = self.session.scalar(select(Provider).where(provider_table.c.kind == kind))
        return None if provider is None else self._track(provider)
