"""Proposals command handlers.

Answering asks for the run that acts on the answer (``ProposalAnswered``): ``tasks`` queues it, unless the option
picked carries an action Charles does itself (approving a merge request), then closes the proposal. Resolving and
settling raise ``ProposalResolved``: ``tasks`` frees the worktrees nothing needs anymore.
"""

from dataclasses import asdict
from pathlib import Path

from charles.core.clock import now
from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.core.registry import command_handler
from charles.integrations import ratelimit
from charles.integrations import registry
from charles.integrations.agent_cli import launcher
from charles.integrations.agent_cli import rules as cli_rules
from charles.integrations.base import ProviderError
from charles.integrations.gitlab import actions as gitlab_actions
from charles.modules.proposals.domain.commands import AnswerProposal
from charles.modules.proposals.domain.commands import Propose
from charles.modules.proposals.domain.commands import ResolveProposal
from charles.modules.proposals.domain.commands import SettleProposals
from charles.modules.proposals.domain.commands import WaitProposal
from charles.modules.proposals.domain.events import ProposalAnswered
from charles.modules.proposals.domain.model import ANSWERABLE
from charles.modules.proposals.domain.model import REASON_MAX
from charles.modules.proposals.domain.model import RUN
from charles.modules.proposals.domain.model import OriginRun
from charles.modules.proposals.domain.model import Proposal
from charles.modules.proposals.domain.model import ProposingRun
from charles.modules.proposals.domain.model import Subject
from charles.modules.proposals.domain.model import Thread
from charles.modules.proposals.domain.model import clean_options
from charles.modules.proposals.domain.model import clean_wording
from charles.modules.proposals.domain.model import one_line
from charles.modules.proposals.domain.prompt import GENERIC_THREAD
from charles.modules.proposals.domain.prompt import ThreadWording
from charles.modules.proposals.domain.prompt import answer_prompt
from charles.modules.proposals.repository import ProposalRepository
from charles.modules.proposals.service.unit_of_work import ProposalsUnitOfWork

DEFAULT_CLI = "claude"


def _get(repository: ProposalRepository, proposal_id: int) -> Proposal:
    """The proposal with this id.

    Raises:
        NotFoundError: No such proposal.
    """
    row = repository.get_by_id(proposal_id)
    if row is None:
        raise NotFoundError(f"Proposal {proposal_id} not found")
    return row


def _thread(url: str | None) -> Thread | None:
    """The provider thread ``url`` points to, as the proposals domain knows it."""
    parsed = registry.parse_thread(url) if url else None
    return Thread(**asdict(parsed)) if parsed is not None else None


def _wording(kind: str) -> ThreadWording:
    """How the provider of ``kind`` names its threads in a run's prompt (the generic wording otherwise)."""
    found = registry.thread_wording(kind)
    return ThreadWording(noun=found.noun, work=found.work) if found is not None else GENERIC_THREAD


def _subject(url: str | None, title: str, run: ProposingRun | None) -> Subject:
    """What a new proposal is about: the provider thread of ``url``, else the run (and the inbox item it works on)."""
    return Subject.of(
        url,
        title,
        thread=_thread(url),
        run=(run.run_id, run.project_dir) if run is not None else None,
        item=run.item if run is not None else None,
    )


def _asked_again(repository: ProposalRepository, subject: Subject, reason: str, again: str | None) -> str:
    """The reason of a new proposal on a thread whose decision was already taken, saying what changed since.

    Asking again needs ``again``: without it the agent gets the decision instead, and acts on it. A run's own
    proposals are left out: their subject is the run (an approval at a new head is a new question).

    Raises:
        InvalidOperationError: A decision was already taken on this thread, and ``again`` says nothing.
    """
    if subject.kind == RUN:
        return reason
    prior = repository.last_resolved_on(subject.key)
    if prior is None:
        return reason
    changed = one_line(again or "")
    if not changed:
        raise InvalidOperationError(
            f"Already decided on this thread in proposal {prior.id} ({prior.title}): {prior.decision()}. "
            "Act on that decision. Ask again only if something changed since (a new reviewer comment, a new "
            'fact): run the same command with --again "<what changed>".'
        )
    return f"**Asked again** after proposal {prior.id} ({prior.decision()}), because: {changed}\n\n{reason}"[
        :REASON_MAX
    ]


@command_handler(Propose)
def propose(cmd: Propose, proposals_uow: ProposalsUnitOfWork) -> int | None:
    """Create the proposal, or update the active one on the same subject (a new run proposing again).

    ``DomainValidationError`` for bad options, link or title, or no subject (neither a thread nor a run);
    ``InvalidOperationError`` when answered and another session is working on the answer.

    Raises:
        InvalidOperationError: Another run created and resolved the same subject meanwhile.
    """
    choices = clean_options(cmd.options, cmd.recommended)
    title, reason = clean_wording(cmd.title, cmd.reason)
    run = cmd.run
    with proposals_uow:
        repository = proposals_uow.repository
        row = None
        if run is not None and run.proposal_id is not None and not (cmd.url or "").strip():
            # The run continues a proposal (the user's answer): proposing again without a thread asks there.
            continued = repository.get_by_id(run.proposal_id)
            row = continued if continued is not None and continued.continued_by(run.run_id) else None
        subject = None
        if row is None:
            subject = _subject(cmd.url, title, run)
            row = repository.active_on(subject.key)
        if row is None and subject is not None:
            reason = _asked_again(repository, subject, reason, cmd.again)
            created = Proposal.open(
                subject,
                title=title,
                reason=reason,
                options=choices,
                recommended=cmd.recommended,
                task_id=run.run_id if run is not None else None,
                at=now(),
            )
            if repository.add_unique(created):
                proposals_uow.commit()
                return created.id
            row = repository.active_on(subject.key)  # another run created it meanwhile: update that one
        if row is None:
            raise InvalidOperationError("Could not record the proposal, try again")
        row.revise(
            title=title,
            reason=reason,
            options=choices,
            recommended=cmd.recommended,
            run=(run.run_id, run.project_dir) if run is not None else None,
            url=subject.url if subject is not None else None,
            at=now(),
        )
        proposals_uow.commit()
        return row.id


def _project_dir(row: Proposal, origin: OriginRun | None, clone: str | None) -> str:
    """Where a new session runs: the proposing run's project, else the one stored, else the thread's clone.

    Raises:
        InvalidOperationError: None of them is there.
    """
    if origin is not None:
        return origin.project_dir
    if row.project_dir and Path(row.project_dir).is_dir():
        return row.project_dir
    if row.kind != RUN:
        if clone is not None:
            return clone
        raise InvalidOperationError(f"No clone of {row.project} in the workspace to work on the answer")
    raise InvalidOperationError("The run that proposed this is gone: no folder to work on the answer")


@command_handler(AnswerProposal)
def answer_proposal(cmd: AnswerProposal, proposals_uow: ProposalsUnitOfWork) -> None:
    """Record the user's answer and ask for the session that acts on it (``ProposalAnswered``).

    An option that carries an action, picked alone (no words), is carried out here instead, with no session.

    Everything that may refuse runs before anything is written: ``NotFoundError`` for an unknown proposal,
    ``InvalidOperationError`` when it is not waiting for an answer or there is no folder to work on it,
    ``DomainValidationError`` for neither an option nor text, or an option out of range. ``tasks`` queues the
    run; one it cannot queue fails, and its reason comes back into the chat like any run's end.

    Raises:
        InvalidOperationError: Another answer claimed it first (another tab, a double click).
    """
    context = cmd.context
    with proposals_uow:
        repository = proposals_uow.repository
        row = _get(repository, cmd.proposal_id)
        message = row.answer_message(text=cmd.text, option=cmd.option)
        action = row.action_of(text=cmd.text, option=cmd.option)
        host = context.gitlab_host
        if action is None:
            _hand_to_session(row, message, cmd, repository)
        else:
            if host is None:
                raise InvalidOperationError("Turn on GitLab in Settings: this option approves through it")
            if not repository.claim(row):
                raise InvalidOperationError("This proposal is not waiting for an answer")
            row.answered(message, option=cmd.option, at=now())
        proposals_uow.commit()
    if action is not None and host is not None:
        _approve(cmd.proposal_id, action, host, proposals_uow)


def _hand_to_session(row: Proposal, message: str, cmd: AnswerProposal, repository: ProposalRepository) -> None:
    """Ask for the session that acts on the answer (``ProposalAnswered``), resumed when it can be.

    Raises:
        InvalidOperationError: No folder to work on it, or another answer claimed it first.
    """
    context = cmd.context
    origin = context.origin
    resume = origin.resume_external_id if origin is not None else None
    cli = origin.cli if origin is not None and origin.cli in launcher.RUN_TEMPLATES else DEFAULT_CLI
    project_dir = _project_dir(row, origin, context.clone)
    # Claim it: two answers at once (two tabs, a double click) must not start two sessions.
    if not repository.claim(row):
        raise InvalidOperationError("This proposal is not waiting for an answer")
    row.answered(message, option=cmd.option, at=now())
    assert row.id is not None  # ruff: ignore[assert] - loaded from the database
    row.events.append(
        ProposalAnswered(
            proposal_id=row.id,
            title=row.answer_title,
            prompt=answer_prompt(
                row,
                message,
                name=context.name,
                language=context.language,
                resumed=resume is not None,
                thread=_wording(row.kind),
            ),
            project_dir=project_dir,
            cli=cli,
            model=origin.model if origin is not None else None,
            effort=origin.effort if origin is not None else None,
            allowed_tools=(origin.allowed_tools if origin is not None else ())
            or tuple(cli_rules.default_allowed_tools(cli, context.provider_tools)),
            # The agent's run: the runner keeps it from overlapping the agent's other runs.
            agent_id=origin.agent_id if origin is not None else None,
            source_item_id=context.item_id,
            resume_external_id=resume,
            # The session lives in that folder: it must run there again.
            worktree_path=origin.worktree_path if resume is not None and origin is not None else None,
            workspace_folders=context.workspace_folders,
            docs_page=context.docs_page,
        )
    )


def _approve(proposal_id: int, action: dict[str, str], host: str, proposals_uow: ProposalsUnitOfWork) -> None:
    """Approve outside any transaction (``glab`` takes seconds), then close the proposal saying what happened.

    GitLab's refusal (head moved, already approved, not allowed) closes it too: the next watch run proposes again
    on the new head. An unexpected error closes it as well, so it never stays answered with nobody on it.
    """
    ref, sha = action["ref"], action["sha"]
    summary = f"Not approved: {ref} at {sha[:8]}, unexpected error (see Charles' log)."
    try:
        with ratelimit.for_provider("gitlab"):
            gitlab_actions.approve(host, ref, sha=sha)
        summary = f"Approved {ref} at {sha[:8]}."
    except (ProviderError, DomainValidationError) as exc:
        summary = f"Not approved: {exc.message}"
    finally:
        with proposals_uow:
            _get(proposals_uow.repository, proposal_id).resolve(summary=summary, by="charles", at=now())
            proposals_uow.commit()


@command_handler(ResolveProposal)
def resolve_proposal(cmd: ResolveProposal, proposals_uow: ProposalsUnitOfWork) -> None:
    """Close a proposal (already resolved: nothing changes); ``tasks`` frees the worktree it kept.

    ``NotFoundError`` for an unknown proposal.
    """
    with proposals_uow:
        row = _get(proposals_uow.repository, cmd.proposal_id)
        row.resolve(summary=cmd.summary, by=cmd.by, at=now())
        proposals_uow.commit()


@command_handler(WaitProposal)
def wait_proposal(cmd: WaitProposal, proposals_uow: ProposalsUnitOfWork) -> None:
    """Park a proposal on what someone else must do: ``NotFoundError``, ``InvalidOperationError`` when resolved."""
    with proposals_uow:
        _get(proposals_uow.repository, cmd.proposal_id).wait(cmd.on, at=now())
        proposals_uow.commit()


@command_handler(SettleProposals)
def settle_proposals(_cmd: SettleProposals, proposals_uow: ProposalsUnitOfWork) -> int:
    """Close the open or waiting proposals whose inbox items all left it (MR merged or closed, task done).

    A proposal with no item (a run's own) stays: only you or the agent close it. One an agent is working on
    stays too; it is settled once that run ends, unless the run was orphaned with its process still alive: that
    proposal stays answered until you resolve it (see ``ReconcileOrphans``). ``tasks`` frees the worktrees they
    kept. Returns how many closed.
    """
    with proposals_uow:
        repository = proposals_uow.repository
        rows = [r for r in repository.active() if r.status in ANSWERABLE]
        states = repository.item_states(r.ref for r in rows)
        closed = 0
        for row in rows:
            if states.get(row.ref) != {"done"}:
                continue  # still in the inbox (open or snoozed), or never had an item
            summary = f"Closed: {row.ref} left the inbox (merged, closed or done)."
            row.resolve(summary=summary, by="charles", at=now())
            closed += 1
        proposals_uow.commit()
    return closed
