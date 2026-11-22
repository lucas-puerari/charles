"""Proposals read side: the proposals and the inbox items they belong to."""

from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.inbox import attention_item_table
from charles.database.orm.tables.proposal import proposal_table
from charles.modules.proposals.domain.model import ACTIVE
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
