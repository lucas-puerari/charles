"""Attention item repository."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.repository import AbstractRepository
from charles.database.orm.tables.inbox import attention_item_table
from charles.modules.inbox.domain.model import AttentionItem


class AttentionItemRepository(AbstractRepository[AttentionItem]):
    """Load and store inbox items."""

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def _get_all(self) -> list[AttentionItem]:
        return list(self.session.scalars(select(AttentionItem)))

    def _get_by_id(self, entity_id: int) -> AttentionItem | None:
        return self.session.get(AttentionItem, entity_id)

    def _add(self, entity: AttentionItem) -> None:
        self.session.add(entity)

    def _delete(self, entity: AttentionItem) -> None:
        self.session.delete(entity)

    def for_provider(self, provider_id: int) -> list[AttentionItem]:
        """Every item of a provider, whatever its state (tracked)."""
        query = select(AttentionItem).where(attention_item_table.c.provider_id == provider_id)
        return [self._track(i) for i in self.session.scalars(query)]

    def with_ids(self, item_ids: Iterable[int]) -> list[AttentionItem]:
        """The items among ``item_ids`` that exist (tracked)."""
        query = select(AttentionItem).where(attention_item_table.c.id.in_(list(item_ids)))
        return [self._track(i) for i in self.session.scalars(query)]

    def detach(self, item: AttentionItem) -> AttentionItem:
        """Keep ``item`` readable after the unit of work ends (its rollback would expire it)."""
        self.session.expunge(item)
        return item
