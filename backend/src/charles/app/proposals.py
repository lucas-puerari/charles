"""Proposing and answering: what they read outside the proposals module, passed in its commands.

The run proposing and the one a proposal follows (tasks, sessions), the inbox item, the profile, the providers'
rules and the workspace.
"""

from pathlib import Path

from sqlalchemy.orm import Session

from charles.app.runs import run_context
from charles.core.exceptions import NotFoundError
from charles.integrations.agent_cli import launcher
from charles.integrations.git.repos import find_repos
from charles.modules.agents import views as agent_views
from charles.modules.inbox import views as inbox_views
from charles.modules.profile import views as profile_views
from charles.modules.proposals import views as proposal_views
from charles.modules.proposals.domain.model import RUN
from charles.modules.proposals.domain.model import AnswerContext
from charles.modules.proposals.domain.model import OriginRun
from charles.modules.proposals.domain.model import Proposal
from charles.modules.proposals.domain.model import ProposingRun
from charles.modules.providers import views as provider_views
from charles.modules.sessions import views as session_views
from charles.modules.tasks import views as task_views
from charles.modules.tasks.domain.model import Task
from charles.modules.workspace import views as workspace_views


def proposing_run(session: Session, run_id: int | None) -> ProposingRun | None:
    """The run proposing (``CHARLES_RUN_ID``), with the inbox item it works on.

    Raises:
        NotFoundError: Unknown run.
    """
    if run_id is None:
        return None
    run = task_views.find_run(session, run_id)
    if run is None:
        raise NotFoundError(f"Run {run_id} not found")
    item = inbox_views.find_item(session, run.source_item_id) if run.source_item_id is not None else None
    return ProposingRun(
        run_id=run_id,
        project_dir=run.project_dir,
        proposal_id=run.proposal_id,
        item=(item.payload.get("ref"), item.project, item.url) if item is not None else None,
    )


def _resumable(session: Session, run: Task) -> str | None:
    """The CLI session id to resume: its CLI can resume a session and its worktree is still there."""
    if run.cli not in launcher.RESUME_TEMPLATES or run.session_id is None:
        return None
    if not run.worktree_path or not Path(run.worktree_path).is_dir():
        return None
    found = session_views.find_session(session, run.session_id)
    return found.external_id if found is not None else None


def _origin(session: Session, row: Proposal) -> OriginRun | None:
    """The run the proposal follows, if it still exists.

    A run of an agent answers with the agent's settings as they are now, not as they were when it ran: when the
    agent moved to another CLI (its own hit a usage limit, say), the answer starts a new session there, since a
    CLI resumes only its own sessions.
    """
    run = task_views.find_run(session, row.task_id) if row.task_id is not None else None
    if run is None or run.id is None:
        return None
    # A deleted agent leaves its runs with no agent (``ON DELETE SET NULL``): one named here exists.
    agent = agent_views.get_agent(session, run.agent_id) if run.agent_id is not None else None
    if agent is not None and agent.cli != run.cli:
        return OriginRun(
            run_id=run.id,
            cli=agent.cli,
            model=agent.model,
            effort=agent.effort,
            allowed_tools=tuple(agent.allowed_tools),
            agent_id=run.agent_id,
            project_dir=run.project_dir,
            worktree_path=None,
            resume_external_id=None,
        )
    return OriginRun(
        run_id=run.id,
        cli=run.cli,
        model=run.model,
        effort=run.effort,
        allowed_tools=tuple(run.allowed_tools),
        agent_id=run.agent_id,
        project_dir=run.project_dir,
        worktree_path=run.worktree_path,
        resume_external_id=_resumable(session, run),
    )


def _clone(session: Session, row: Proposal, origin: OriginRun | None) -> str | None:
    """The workspace clone (not a worktree) of the thread's project, when the answer has no other folder."""
    if origin is not None or row.kind == RUN or (row.project_dir and Path(row.project_dir).is_dir()):
        return None
    repos = find_repos(workspace_views.get_folders(session))
    found = next((r for r in repos if not r.worktree and (r.remote or "").lower() == row.project.lower()), None)
    return found.path if found is not None else None


def answer_context(session: Session, proposal_id: int) -> AnswerContext:
    """What answering ``proposal_id`` reads outside the proposals module (``NotFoundError``: unknown proposal)."""
    row = proposal_views.get_proposal(session, proposal_id)
    origin = _origin(session, row)
    item = inbox_views.open_item_for(session, row.ref)
    profile = profile_views.get_profile(session)
    context = run_context(session)
    gitlab = provider_views.find_provider(session, "gitlab")
    return AnswerContext(
        origin=origin,
        item_id=item.id if item is not None else None,
        clone=_clone(session, row, origin),
        name=profile.name,
        language=profile.language,
        provider_tools=provider_views.active_run_tools(session),
        workspace_folders=context.workspace_folders,
        docs_page=context.docs_page,
        gitlab_host=str(gitlab.runtime_config().get("host") or "gitlab.com")
        if gitlab is not None and gitlab.is_active()
        else None,
    )
