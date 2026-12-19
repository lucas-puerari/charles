"""Proposals event handlers: the runs a proposal follows (``tasks`` events).

The run acting on an answer is queued (``RunQueued``): the proposal follows it. A run that continued a proposal
ends (``RunFinished``): its final message goes into the chat, and the proposal goes back to the user.
"""

from charles.core.clock import now
from charles.core.registry import event_handler
from charles.modules.proposals.domain.model import ANSWERED
from charles.modules.proposals.service.unit_of_work import ProposalsUnitOfWork
from charles.modules.tasks.domain.events import RunFinished
from charles.modules.tasks.domain.events import RunQueued


@event_handler(RunQueued)
def follow_queued_run(event: RunQueued, proposals_uow: ProposalsUnitOfWork) -> None:
    """The run acting on the answer is queued: the proposal follows it (unless it was resolved meanwhile)."""
    with proposals_uow:
        row = proposals_uow.repository.get_by_id(event.proposal_id)
        if row is None or row.status != ANSWERED:
            return
        row.handed_to(event.run_id, now())
        proposals_uow.commit()


@event_handler(RunFinished)
def hand_back_run_end(event: RunFinished, proposals_uow: ProposalsUnitOfWork) -> None:
    """Put the final message of a run that continued a proposal into its chat; back to the user unless resolved.

    Not when its process still runs unfollowed (``hand_back`` false): an answer would resume the session beside it.
    """
    if event.proposal_id is None or not event.hand_back:
        return
    with proposals_uow:
        row = proposals_uow.repository.get_by_id(event.proposal_id)
        if row is None:
            return
        row.run_ended(event.run_id, event.output, ok=event.ok, at=now(), usage_limit=event.usage_limit)
        proposals_uow.commit()
