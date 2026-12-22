"""Proposals read side: the proposals, the inbox items they belong to, and how decisions went over a period."""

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
from charles.database.orm.tables.proposal import proposal_table
from charles.modules.proposals.domain.model import ACTIVE
from charles.modules.proposals.domain.model import RESOLVED
from charles.modules.proposals.domain.model import Proposal


def get_proposal(session: Session, proposal_id: int) -> Proposal:
    """A proposal by id.

    Raises:
        NotFoundError: No such proposal.
    """
    row = session.get(Proposal, proposal_id)
    if row is None:
        raise NotFoundError(f"Proposal {proposal_id} not found")
    return row


def active(session: Session) -> list[Proposal]:
    """Proposals still waiting for the user or for the session working on the answer, oldest first."""
    query = select(Proposal).where(proposal_table.c.status.in_(ACTIVE)).order_by(proposal_table.c.created_at)
    return list(session.scalars(query))


def closed(session: Session, *, ref: str | None = None, project: str | None = None, limit: int = 50) -> list[Proposal]:
    """Decisions already taken (resolved proposals), newest first; on the item ``ref`` or in ``project`` if given."""
    c = proposal_table.c
    query = select(Proposal).where(c.status == RESOLVED)
    if ref:
        query = query.where(c.ref == ref)
    if project:
        query = query.where(func.lower(c.project) == project.lower())
    return list(session.scalars(query.order_by(c.resolved_at.desc(), c.id.desc()).limit(limit)))


def anchors(session: Session, refs: set[str]) -> dict[str, tuple[str, str]]:
    """``ref -> (source, kind)`` of the inbox items proposals belong to, open or not.

    An item that left the inbox still says where it came from; the most recently updated wins on a shared ref.
    """
    if not refs:
        return {}
    items = attention_item_table.c
    ref = func.json_extract(items.payload, "$.ref")
    rows = session.execute(select(ref, items.source, items.kind).where(ref.in_(refs)).order_by(items.updated_at))
    return {r: (source, kind) for r, source, kind in rows}


# --------------------------------------------------------------------------------------------- insights


@dataclass(frozen=True)
class DecisionInsights:
    """Decisions agents asked for since a moment, how many were resolved, how long that took, and the open ones now."""

    asked: int
    resolved: int
    open: int
    median_resolve_seconds: float | None


def decision_insights(session: Session, since: datetime, until: datetime) -> DecisionInsights:
    """How the decisions agents asked for went from ``since`` to ``until`` (excluded); ``open`` is what is open now."""
    c = proposal_table.c

    def within(moment: datetime | None) -> bool:
        return moment is not None and since <= aware(moment) < until

    rows = session.execute(
        select(c.status, c.created_at, c.resolved_at).where(
            or_(c.status.in_(ACTIVE), c.created_at >= since, c.resolved_at >= since)
        )
    ).all()
    resolved = [r for r in rows if within(r.resolved_at)]
    spans = [(aware(r.resolved_at) - aware(r.created_at)).total_seconds() for r in resolved]
    return DecisionInsights(
        asked=sum(within(r.created_at) for r in rows),
        resolved=len(resolved),
        open=sum(r.status in ACTIVE for r in rows),
        median_resolve_seconds=median(spans) if spans else None,
    )
