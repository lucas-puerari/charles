"""The sessions Charles starts (runs), from an inbox item or not."""

from fastapi import APIRouter
from fastapi import Request
from fastapi import Response
from fastapi import status

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.app.runs import disabled_message
from charles.app.runs import enabled_clis
from charles.app.runs import queue_run_command
from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import NotFoundError
from charles.integrations.agent_cli import launcher
from charles.integrations.agent_cli import models as model_service
from charles.integrations.agent_cli import rules as cli_rules
from charles.integrations.agent_cli import status as agent_cli_status
from charles.interfaces.rest.runs.schemas.run import AgentCliStatus
from charles.interfaces.rest.runs.schemas.run import CleanIn
from charles.interfaces.rest.runs.schemas.run import CliSwitchIn
from charles.interfaces.rest.runs.schemas.run import EffortOut
from charles.interfaces.rest.runs.schemas.run import ModelOut
from charles.interfaces.rest.runs.schemas.run import RunIn
from charles.interfaces.rest.runs.schemas.run import RunOut
from charles.interfaces.rest.runs.schemas.run import run_out
from charles.modules.inbox import views as inbox_views
from charles.modules.sessions import views as session_views
from charles.modules.tasks import views
from charles.modules.tasks.domain.commands import MarkRunClean
from charles.modules.workspace.domain.commands import SetCliEnabled

router = APIRouter()


@router.get("/clis")
def run_clis(database: DatabaseDep) -> list[str]:
    """Agent CLIs Charles can start (those turned on)."""
    enabled = enabled_clis(database)
    return [cli for cli in launcher.RUN_TEMPLATES if cli in enabled]


def _cli_status(database: DatabaseDep) -> list[AgentCliStatus]:
    enabled = enabled_clis(database)
    probed = {s["cli"]: s for s in agent_cli_status.statuses(enabled)}
    return [
        AgentCliStatus.model_validate(probed[cli])
        if cli in probed
        else AgentCliStatus(cli=cli, enabled=False, installed=False, configured=False, path=None)
        for cli in launcher.RUN_TEMPLATES
    ]


@router.get("/cli-status")
def run_cli_status(database: DatabaseDep) -> list[AgentCliStatus]:
    """Every agent CLI: on or off, and whether one turned on is installed and configured (one off is not probed)."""
    return _cli_status(database)


@router.put("/clis/{cli}")
def set_cli(cli: str, body: CliSwitchIn, bus: MessageBusDep, database: DatabaseDep) -> list[AgentCliStatus]:
    """Turn an agent CLI on or off: off, its files are never read and Charles never starts it."""
    if cli not in launcher.RUN_TEMPLATES:
        raise NotFoundError(f"Charles does not know the CLI {cli!r}")
    bus.handle(SetCliEnabled(cli=cli, enabled=body.enabled))
    return _cli_status(database)


@router.get("/efforts")
def run_efforts(database: DatabaseDep) -> list[EffortOut]:
    """Effort levels per CLI Charles can start, from lowest to highest."""
    enabled = enabled_clis(database)
    return [
        EffortOut(cli=cli, levels=list(cli_rules.EFFORT_LEVELS.get(cli, ())), custom=cli in cli_rules.OPEN_EFFORT)
        for cli in launcher.RUN_TEMPLATES
        if cli in enabled
    ]


@router.get("/models")
def run_models(cli: str, request: Request, database: DatabaseDep) -> list[ModelOut]:
    """Models the CLI can run: what it lists (aliases for claude) plus those seen in its sessions."""
    if cli in launcher.RUN_TEMPLATES and cli not in enabled_clis(database):
        raise DomainValidationError(disabled_message(cli))
    catalog: model_service.ModelCatalog = request.app.state.model_catalog
    with database.session() as session:
        return [
            ModelOut(id=m.id, label=m.label, provider=m.provider)
            for m in catalog.available(cli, session_views.models_seen(session, cli))
        ]


@router.post("", status_code=status.HTTP_201_CREATED)
def start_run(body: RunIn, bus: MessageBusDep, database: DatabaseDep) -> RunOut:
    """Start an agent CLI headless in a worktree of the project (picked up within seconds).

    With ``agent_id``, the agent's prompt goes before the instructions, and without ``model`` (``effort``) the
    agent's is used when the run uses the agent's CLI (a model or level of one CLI means nothing to another).
    The run records the prompt version it starts from: the agent's, otherwise the one for the item's kind.
    """
    with database.session() as session:
        command = queue_run_command(
            session,
            title=body.title,
            prompt=body.prompt,
            project_dir=body.project_dir,
            cli=body.cli,
            source_item_id=body.source_item_id,
            agent_id=body.agent_id,
            model=body.model,
            effort=body.effort,
        )
    run_id = bus.handle(command)
    with database.session() as session:
        return run_out(views.get_run(session, run_id))


# The inbox item kind whose runs review someone else's merge or pull request.
REVIEW_KIND = "review_requested"


@router.post("/{run_id}/clean", status_code=status.HTTP_204_NO_CONTENT)
def mark_clean(run_id: int, body: CleanIn, bus: MessageBusDep, database: DatabaseDep) -> Response:
    """A running review found nothing to report on ``sha`` (``charles review-clean``).

    The inbox then offers Approve on the merge request while its head is still ``sha``. 422 for a run that does
    not review a merge request, 409 once it ended.
    """
    with database.session() as session:
        run = views.get_run(session, run_id)
        item = inbox_views.find_item(session, run.source_item_id) if run.source_item_id is not None else None
        if item is None or item.kind != REVIEW_KIND:
            raise DomainValidationError("This run does not review a merge request started from the inbox")
    bus.handle(MarkRunClean(run_id=run_id, sha=body.sha))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
