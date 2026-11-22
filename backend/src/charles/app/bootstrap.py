"""Wire the message bus: handlers found in the registry, bound to the dependencies their signatures name.

To wire a bounded context: import its handler modules below (registration happens on import) and add its
Unit of Work to :func:`_create_uows`, under the parameter name its handlers use (``<context>_uow``).
"""

from functools import partial
import inspect
from typing import Any

from charles.core.messagebus import BoundHandler
from charles.core.messagebus import MessageBus
from charles.core.module.service.unit_of_work import AbstractUnitOfWork
from charles.core.registry import Handler
from charles.core.registry import get_command_handlers
from charles.core.registry import get_event_handlers
from charles.database.engine import Database
from charles.modules.agents.service.handlers import command_handlers as _agents_cmd  # ruff: ignore[unused-import]
from charles.modules.agents.service.handlers import event_handlers as _agents_evt  # ruff: ignore[unused-import]
from charles.modules.agents.service.unit_of_work import AgentsUnitOfWork

# Import the handler modules: they register themselves in charles.core.registry.
from charles.modules.inbox.service.handlers import command_handlers as _inbox_cmd  # ruff: ignore[unused-import]
from charles.modules.inbox.service.handlers import event_handlers as _inbox_evt  # ruff: ignore[unused-import]
from charles.modules.inbox.service.unit_of_work import InboxUnitOfWork
from charles.modules.profile.service.handlers import command_handlers as _profile_cmd  # ruff: ignore[unused-import]
from charles.modules.profile.service.handlers import event_handlers as _profile_evt  # ruff: ignore[unused-import]
from charles.modules.profile.service.unit_of_work import ProfileUnitOfWork
from charles.modules.prompts.service.handlers import command_handlers as _prompts_cmd  # ruff: ignore[unused-import]
from charles.modules.prompts.service.handlers import event_handlers as _prompts_evt  # ruff: ignore[unused-import]
from charles.modules.prompts.service.unit_of_work import PromptsUnitOfWork
from charles.modules.proposals.service.handlers import command_handlers as _proposals_cmd  # ruff: ignore[unused-import]
from charles.modules.proposals.service.handlers import event_handlers as _proposals_evt  # ruff: ignore[unused-import]
from charles.modules.proposals.service.unit_of_work import ProposalsUnitOfWork
from charles.modules.providers.service.handlers import command_handlers as _providers_cmd  # ruff: ignore[unused-import]
from charles.modules.providers.service.handlers import event_handlers as _providers_evt  # ruff: ignore[unused-import]
from charles.modules.providers.service.unit_of_work import ProvidersUnitOfWork
from charles.modules.schedules.service.handlers import command_handlers as _schedules_cmd  # ruff: ignore[unused-import]
from charles.modules.schedules.service.handlers import event_handlers as _schedules_evt  # ruff: ignore[unused-import]
from charles.modules.schedules.service.unit_of_work import SchedulesUnitOfWork
from charles.modules.sessions.service.handlers import command_handlers as _sessions_cmd  # ruff: ignore[unused-import]
from charles.modules.sessions.service.handlers import event_handlers as _sessions_evt  # ruff: ignore[unused-import]
from charles.modules.sessions.service.unit_of_work import SessionsUnitOfWork
from charles.modules.tasks.service.handlers import command_handlers as _tasks_cmd  # ruff: ignore[unused-import]
from charles.modules.tasks.service.handlers import event_handlers as _tasks_evt  # ruff: ignore[unused-import]
from charles.modules.tasks.service.unit_of_work import TasksUnitOfWork
from charles.modules.workspace.service.handlers import command_handlers as _workspace_cmd  # ruff: ignore[unused-import]
from charles.modules.workspace.service.handlers import event_handlers as _workspace_evt  # ruff: ignore[unused-import]
from charles.modules.workspace.service.unit_of_work import WorkspaceUnitOfWork


def _create_uows(database: Database) -> dict[str, AbstractUnitOfWork]:
    """A fresh Unit of Work per bounded context, keyed by the parameter name handlers ask for."""
    factory = database.session_factory
    return {
        "profile_uow": ProfileUnitOfWork(factory),
        "prompts_uow": PromptsUnitOfWork(factory),
        "agents_uow": AgentsUnitOfWork(factory),
        "workspace_uow": WorkspaceUnitOfWork(factory),
        "sessions_uow": SessionsUnitOfWork(factory),
        "providers_uow": ProvidersUnitOfWork(factory),
        "inbox_uow": InboxUnitOfWork(factory),
        "tasks_uow": TasksUnitOfWork(factory),
        "schedules_uow": SchedulesUnitOfWork(factory),
        "proposals_uow": ProposalsUnitOfWork(factory),
    }


def bootstrap(
    database: Database,
    *,
    dependencies: dict[str, Any] | None = None,
    raise_on_event_error: bool = False,
) -> MessageBus:
    """A message bus whose handlers get their units of work (and any extra ``dependencies``) injected.

    Args:
        database: Where the units of work open their sessions.
        dependencies: Replace the units of work (tests pass fakes) or add other collaborators.
        raise_on_event_error: Let a failing event handler stop dispatch (tests).
    """
    uows = _create_uows(database)
    extra = dependencies or {}
    uows |= {k: v for k, v in extra.items() if isinstance(v, AbstractUnitOfWork)}
    deps: dict[str, Any] = {**uows, **extra}
    return MessageBus(
        uows=uows,
        command_handlers={t: _inject(h, deps) for t, h in get_command_handlers().items()},
        event_handlers={t: [_inject(h, deps) for h in hs] for t, hs in get_event_handlers().items()},
        raise_on_event_error=raise_on_event_error,
    )


def _inject(handler: Handler, dependencies: dict[str, Any]) -> BoundHandler:
    """Bind the dependencies the handler's signature names; the message stays its first argument."""
    params = inspect.signature(handler).parameters
    return partial(handler, **{k: v for k, v in dependencies.items() if k in params})
