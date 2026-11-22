"""Inbox read side."""

from datetime import datetime

from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.inbox import attention_item_table
from charles.database.orm.tables.inbox import attention_item_table as t
from charles.modules.inbox.domain.model import DONE
from charles.modules.inbox.domain.model import OPEN
from charles.modules.inbox.domain.model import SNOOZED
from charles.modules.inbox.domain.model import AttentionItem


def get_item(session: Session, item_id: int) -> AttentionItem:
    """The item with this id.

    Raises:
        NotFoundError: No such item.
    """
    item = session.get(AttentionItem, item_id)
    if item is None:
        raise NotFoundError("Item not found")
    return item


def open_items(session: Session, at: datetime) -> list[AttentionItem]:
    """Open items, and snoozed ones whose time has come at ``at``; most recently updated first."""
    back = (t.c.state == SNOOZED) & (t.c.snooze_until <= at)
    query = select(AttentionItem).where(or_(t.c.state == OPEN, back)).order_by(t.c.updated_at.desc())
    return list(session.scalars(query))


def snoozed_items(session: Session, at: datetime) -> list[AttentionItem]:
    """Items still snoozed at ``at``, soonest back first."""
    query = select(AttentionItem).where(t.c.state == SNOOZED, t.c.snooze_until > at).order_by(t.c.snooze_until)
    return list(session.scalars(query))


def open_count(session: Session, provider_id: int | None) -> int:
    """How many items of a provider are not done."""
    count = session.scalar(select(func.count()).where(t.c.provider_id == provider_id, t.c.state != DONE))
    return count or 0


def find_item(session: Session, item_id: int) -> AttentionItem | None:
    """The item, if it still exists."""
    return session.get(AttentionItem, item_id)


def open_item_for(session: Session, ref: str) -> AttentionItem | None:
    """An open item with this ref (``payload.ref``), the oldest first."""
    items = attention_item_table.c
    query = (
        select(AttentionItem)
        .where(items.state == "open", func.json_extract(items.payload, "$.ref") == ref)
        .order_by(items.id)
        .limit(1)
    )
    return session.scalar(query)
