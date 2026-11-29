"""Inbox read side: the items, and how they came and went over a period."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from statistics import median

from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.core.time import aware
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


# --------------------------------------------------------------------------------------------- insights


@dataclass(frozen=True)
class KindFlow:
    """Items of one kind: arrived and resolved in the period, and not done now."""

    kind: str
    arrived: int
    resolved: int
    open: int


@dataclass(frozen=True)
class InboxInsights:
    """Items that arrived and were resolved since a moment, how long the resolved ones stayed, and the backlog now.

    ``median_open_seconds`` runs from when Charles first saw an item to when it left the inbox (the source resolved
    it, or you marked it done), not to when you acted on it.
    """

    arrived: int
    resolved: int
    open: int
    median_open_seconds: float | None
    by_kind: list[KindFlow]


def inbox_insights(session: Session, since: datetime, until: datetime) -> InboxInsights:
    """How the inbox moved from ``since`` to ``until`` (excluded); ``open`` is what is open now."""
    c = t.c

    def within(moment: datetime | None) -> bool:
        return moment is not None and since <= aware(moment) < until

    rows = session.execute(
        select(c.kind, c.state, c.first_seen_at, c.resolved_at).where(
            or_(c.state != DONE, c.first_seen_at >= since, c.resolved_at >= since)
        )
    ).all()
    flows: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    spans: list[float] = []
    for r in rows:
        counts = flows[r.kind]
        counts[0] += within(r.first_seen_at)
        resolved = within(r.resolved_at)
        counts[1] += resolved
        counts[2] += r.state != DONE
        if resolved:
            spans.append((aware(r.resolved_at) - aware(r.first_seen_at)).total_seconds())
    by_kind = [KindFlow(kind=k, arrived=v[0], resolved=v[1], open=v[2]) for k, v in flows.items()]
    by_kind.sort(key=lambda f: (-(f.arrived + f.open), f.kind))
    return InboxInsights(
        arrived=sum(f.arrived for f in by_kind),
        resolved=sum(f.resolved for f in by_kind),
        open=sum(f.open for f in by_kind),
        median_open_seconds=median(spans) if spans else None,
        by_kind=by_kind,
    )
