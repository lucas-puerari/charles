"""Inbox unit of work."""

from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.inbox.repository import AttentionItemRepository


class InboxUnitOfWork(GenericSqlAlchemyUnitOfWork[AttentionItem, AttentionItemRepository]):
    """A transaction over the inbox items."""

    repository_class = AttentionItemRepository
