"""Proposals repository: proposals, and the inbox items settling them reads."""

from collections.abc import Iterable

from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from charles.core.repository import AbstractRepository
from charles.database.orm.tables.inbox import attention_item_table
from charles.database.orm.tables.proposal import proposal_table
from charles.modules.proposals.domain.model import ACTIVE
from charles.modules.proposals.domain.model import ANSWERABLE
from charles.modules.proposals.domain.model import ANSWERED
from charles.modules.proposals.domain.model import RESOLVED
from charles.modules.proposals.domain.model import Proposal


class ProposalRepository(AbstractRepository[Proposal]):
    """Load and store proposals; also the states of the inbox items they belong to."""

    id_not_found_message = "Proposal {entity_id} not found"

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def _get_all(self) -> list[Proposal]:
        return list(self.session.scalars(select(Proposal).order_by(proposal_table.c.id)))

    def _get_by_id(self, entity_id: int) -> Proposal | None:
        return self.session.get(Proposal, entity_id)

    def _add(self, entity: Proposal) -> None:
        self.session.add(entity)

    def _delete(self, entity: Proposal) -> None:
        self.session.delete(entity)

    # ------------------------------------------------------------- proposals

    def add_unique(self, proposal: Proposal) -> bool:
        """Add a new active proposal; ``False`` when one on the same key was created at the same time.

        The unique index on active keys refuses the second one: the savepoint keeps the transaction usable.
        """
        try:
            with self.session.begin_nested():
                self.session.add(proposal)
        except IntegrityError:
            return False
        self._track(proposal)
        return True

    def active_on(self, key: str) -> Proposal | None:
        """The active proposal on ``key`` (tracked), if any."""
        query = select(Proposal).where(proposal_table.c.key == key, proposal_table.c.status.in_(ACTIVE))
        row = self.session.scalar(query)
        return None if row is None else self._track(row)

    def last_resolved_on(self, key: str) -> Proposal | None:
        """The proposal on ``key`` closed last, if any: a decision already taken on that subject."""
        query = (
            select(Proposal)
            .where(proposal_table.c.key == key, proposal_table.c.status == RESOLVED)
            .order_by(proposal_table.c.resolved_at.desc(), proposal_table.c.id.desc())
            .limit(1)
        )
        return self.session.scalar(query)

    def active(self) -> list[Proposal]:
        """The active proposals (tracked), oldest first."""
        query = select(Proposal).where(proposal_table.c.status.in_(ACTIVE)).order_by(proposal_table.c.created_at)
        return [self._track(p) for p in self.session.scalars(query)]

    def claim(self, proposal: Proposal) -> bool:
        """Mark it answered only if it still waits for an answer in the database: two answers start one session."""
        claimed = self.session.execute(
            update(Proposal)
            .where(proposal_table.c.id == proposal.id, proposal_table.c.status.in_(ANSWERABLE))
            .values(status=ANSWERED)
            .execution_options(synchronize_session="fetch")
        )
        return getattr(claimed, "rowcount", 1) == 1

    def item_states(self, refs: Iterable[str]) -> dict[str, set[str]]:
        """``ref -> states`` of the inbox items with these refs, whatever their state."""
        wanted = set(refs)
        if not wanted:
            return {}
        items = attention_item_table.c
        ref = func.json_extract(items.payload, "$.ref")
        states: dict[str, set[str]] = {}
        for r, state in self.session.execute(select(ref, items.state).where(ref.in_(wanted))):
            states.setdefault(r, set()).add(state)
        return states
