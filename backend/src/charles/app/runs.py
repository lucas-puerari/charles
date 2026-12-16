"""Queueing a run: what it starts from, read from the agents, prompts, providers, inbox and workspace modules.

``tasks`` never reads them itself: its ``QueueRun`` carries everything, resolved here by the routes and loops.
Following a run in a terminal reads its session the same way: ``RunSessionProbe`` answers the runner from the
sessions module.
"""

from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from charles.app.settings import AGENT_CLIS
from charles.core.clock import as_utc
from charles.core.exceptions import DomainValidationError
from charles.database.engine import Database
from charles.integrations.agent_cli import rules as cli_rules
from charles.integrations.agent_cli.rules import AGENT_CLI_RULES
from charles.modules.agents import views as agent_views
from charles.modules.agents.domain.model import compose
from charles.modules.inbox import views as inbox_views
from charles.modules.prompts import views as prompt_views
from charles.modules.providers import views as provider_views
from charles.modules.providers.domain.catalog import docs_specs
from charles.modules.sessions import views as session_views
from charles.modules.sessions.service import archive
from charles.modules.sessions.service.ingest import conversation
from charles.modules.tasks.domain.commands import QueueRun
from charles.modules.tasks.domain.model import RunContext
from charles.modules.tasks.service.runner import Turn
from charles.modules.workspace import views as workspace_views


def docs_page(session: Session) -> tuple[str, str, str] | None:
    """``(title, url, how to read it)`` of the project documentation: the first active docs provider's."""
    for spec in docs_specs():
        provider = provider_views.find_provider(session, spec.kind)
        if spec.docs is None or provider is None or not provider.is_active():
            continue
        url = provider.config.get(spec.docs.url_key)
        if url:
            return str(provider.config.get(spec.docs.title_key) or "Documentation"), str(url), spec.docs.how
    return None


def run_context(session: Session) -> RunContext:
    """Where a run may go: the workspace folders and the project documentation."""
    return RunContext(workspace_folders=tuple(workspace_views.get_folders(session)), docs_page=docs_page(session))


def queue_run_command(  # ruff: ignore[too-many-parameters]
    session: Session,
    *,
    title: str,
    prompt: str,
    project_dir: str,
    cli: str,
    source_item_id: int | None = None,
    agent_id: int | None = None,
    model: str | None = None,
    effort: str | None = None,
) -> QueueRun:
    """The ``QueueRun`` of a run asked for in the console, with everything it starts from.

    With ``agent_id``, the agent's prompt goes before the instructions, and without ``model`` (``effort``) the
    agent's is used when the run uses the agent's CLI (a model or level of one CLI means nothing to another).
    An inbox run without an agent's rules gets the rules it needs to publish its work. The run records the
    prompt version it starts from: the agent's, otherwise the one for the item's kind.

    ``NotFoundError`` for an unknown inbox item or agent (the item is checked first), ``DomainValidationError``
    for a CLI turned off in Integrations, a model or effort the CLI cannot take (checked before the agent), or an
    include (``{{> Name}}``) that does not expand. The run gets the prompt with its includes expanded.
    """
    if cli in workspace_views.disabled_clis(session):
        raise DomainValidationError(disabled_message(cli))
    if source_item_id is not None:
        inbox_views.get_item(session, source_item_id)
    model, effort = AGENT_CLI_RULES.clean_model(model), AGENT_CLI_RULES.clean_effort(cli, effort)
    allowed: list[str] = []
    if agent_id is not None:
        agent = agent_views.get_agent(session, agent_id)
        prompt = compose(prompt_views.get_prompt(session, agent.prompt_id).body, prompt)
        if cli == agent.cli:
            model = model if model is not None else agent.model
            effort = effort if effort is not None else agent.effort
            allowed = agent.allowed_tools  # permission rules are per CLI too
    allowed = allowed or cli_rules.inbox_allowed_tools(cli, source_item_id, provider_views.active_run_tools(session))
    prompt_id, prompt_version = prompt_views.attribution(session, agent_id=agent_id, source_item_id=source_item_id)
    return QueueRun(
        title=title,
        prompt=prompt_views.expand_includes(session, prompt),
        project_dir=project_dir,
        cli=cli,
        context=run_context(session),
        model=model,
        effort=effort,
        allowed_tools=tuple(allowed),
        agent_id=agent_id,
        source_item_id=source_item_id,
        prompt_id=prompt_id,
        prompt_version=prompt_version,
    )


def disabled_message(cli: str) -> str:
    """Why Charles does not start or read ``cli``."""
    return f"{cli} is turned off in Charles (Integrations, CLIs)"


def enabled_clis(database: Database) -> frozenset[str]:
    """The agent CLIs Charles reads and starts: those not turned off in Integrations."""
    with database.session() as session:
        disabled = set(workspace_views.disabled_clis(session))
    return frozenset(cli for cli in AGENT_CLIS if cli not in disabled)


class RunSessionProbe:
    """What the runner reads of a run's agent session (``SessionProbe``): its turn now, and its last answer."""

    def __init__(self, database: Database, opencode_db: Path) -> None:
        """Read sessions from ``database``; opencode conversations from ``opencode_db``."""
        self.database, self.opencode_db = database, opencode_db

    def turn(self, run_id: int, pid: int) -> Turn | None:
        """The session's status and request count, or ``None`` while it is not known yet.

        Started once its CLI wrote a transcript or made a request; opencode keeps no transcript, and its session is
        known only once its process is seen.
        """
        with self.database.session() as session:
            row = session_views.run_session(session, run_id, pid)
            if row is None:
                return None
            started = row.source_path is not None or row.requests > 0 or row.cli not in conversation.TRANSCRIPT_CLIS
            return Turn(status=row.status, requests=row.requests, started=started)

    def last_answer(self, run_id: int, pid: int, since: datetime) -> str | None:
        """The agent's last answer since ``since``, read now from its CLI's files; ``None``: none, or unreadable.

        An answer without a time counts: only one dated before ``since`` (an earlier run's) is left out.
        """
        with self.database.session() as session:
            row = session_views.run_session(session, run_id, pid)
            if row is None:
                return None
            cli, source_path, external_id, archived = row.cli, row.source_path, row.external_id, row.id
        try:
            source = archive.Source(self.database, archived)
            entries = conversation.read(cli, source_path, external_id, self.opencode_db, source.read)
        except conversation.UnavailableError:
            return None
        return next(
            (
                e.text
                for e in reversed(entries)
                if e.kind == "assistant" and e.text.strip() and (e.ts is None or as_utc(e.ts) >= since)
            ),
            None,
        )
