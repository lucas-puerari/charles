"""Proposals: decisions an agent left to the user, answered from the console (see ``charles.modules.proposals``)."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Query
from fastapi import status
from sqlalchemy.orm import Session

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.app.proposals import answer_context
from charles.app.proposals import proposing_run
from charles.database.engine import Database
from charles.interfaces.rest.proposals.schemas.proposal import AnswerIn
from charles.interfaces.rest.proposals.schemas.proposal import ProposalIn
from charles.interfaces.rest.proposals.schemas.proposal import ProposalOut
from charles.interfaces.rest.proposals.schemas.proposal import ResolveIn
from charles.interfaces.rest.proposals.schemas.proposal import WaitIn
from charles.interfaces.rest.proposals.schemas.proposal import proposal_out
from charles.modules.proposals import views
from charles.modules.proposals.domain.commands import AnswerProposal
from charles.modules.proposals.domain.commands import Propose
from charles.modules.proposals.domain.commands import ResolveProposal
from charles.modules.proposals.domain.commands import WaitProposal
from charles.modules.proposals.domain.model import PROJECT_MAX
from charles.modules.proposals.domain.model import Proposal
from charles.modules.tasks import views as task_views
from charles.modules.tasks.domain.model import Task

router = APIRouter()


def _run(session: Session, row: Proposal) -> Task | None:
    """The run the proposal follows (the one that proposed it, then the one working on the answer), if any."""
    return task_views.find_run(session, row.task_id) if row.task_id is not None else None


def _shown(session: Session, proposal_id: int) -> ProposalOut:
    row = views.get_proposal(session, proposal_id)
    return proposal_out(row, _run(session, row), views.anchors(session, {row.ref}).get(row.ref))


def _read(database: Database, proposal_id: int) -> ProposalOut:
    with database.session() as session:
        return _shown(session, proposal_id)


@router.get("")
def list_proposals(
    database: DatabaseDep,
    *,
    closed: bool = False,
    ref: Annotated[str | None, Query(max_length=PROJECT_MAX)] = None,
    project: Annotated[str | None, Query(max_length=PROJECT_MAX)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ProposalOut]:
    """Proposals waiting for the user or for the session acting on the answer, oldest first.

    ``closed``: the decisions already taken instead, newest first, on the item ``ref`` or in ``project`` if given.
    """
    with database.session() as session:
        rows = views.closed(session, ref=ref, project=project, limit=limit) if closed else views.active(session)
        found = views.anchors(session, {r.ref for r in rows})
        return [proposal_out(row, _run(session, row), found.get(row.ref)) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_proposal(body: ProposalIn, bus: MessageBusDep, database: DatabaseDep) -> ProposalOut:
    """An agent leaves a thread to the user with options (``charles propose``); proposing again updates it."""
    with database.session() as session:
        run = proposing_run(session, body.run_id)
    proposal_id = bus.handle(
        Propose(
            url=body.url or body.thread_url,
            title=body.title,
            reason=body.reason,
            options=[o if isinstance(o, str) else o.model_dump(exclude_none=True) for o in body.options],
            recommended=body.recommended - 1 if body.recommended is not None else None,
            run=run,
            again=body.again,
        )
    )
    return _read(database, proposal_id)


@router.post("/{proposal_id}/answer")
def answer_proposal(proposal_id: int, body: AnswerIn, bus: MessageBusDep, database: DatabaseDep) -> ProposalOut:
    """Answer with an option or words; a session acting on it starts within seconds."""
    option = body.option - 1 if body.option else None
    with database.session() as session:
        context = answer_context(session, proposal_id)
    bus.handle(AnswerProposal(proposal_id=proposal_id, text=body.text, option=option, context=context))
    return _read(database, proposal_id)


@router.post("/{proposal_id}/wait")
def wait_proposal(proposal_id: int, body: WaitIn, bus: MessageBusDep, database: DatabaseDep) -> ProposalOut:
    """Park it on what someone else must do (``charles proposal wait``): it leaves Needs you until then."""
    bus.handle(WaitProposal(proposal_id=proposal_id, on=body.on))
    return _read(database, proposal_id)


@router.post("/{proposal_id}/resolve")
def resolve_proposal(proposal_id: int, body: ResolveIn, bus: MessageBusDep, database: DatabaseDep) -> ProposalOut:
    """Close a proposal (``charles proposal resolve``, or Done in the console); free the worktree it kept."""
    bus.handle(ResolveProposal(proposal_id=proposal_id, summary=body.summary, by=body.by))
    return _read(database, proposal_id)
