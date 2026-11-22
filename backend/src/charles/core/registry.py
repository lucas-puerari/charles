"""Decorator-based handler registry, filled at import time.

Handlers register themselves with :func:`command_handler` and :func:`event_handler`;
``charles.app.bootstrap`` imports the handler modules and reads the registry.
"""

from collections.abc import Callable
from typing import Any

from charles.core.module.domain.commands import Command
from charles.core.module.domain.events import Event

type Handler = Callable[..., Any]

_COMMAND_HANDLERS: dict[type[Command], Handler] = {}
_EVENT_HANDLERS: dict[type[Event], list[Handler]] = {}


def command_handler(command_type: type[Command]) -> Callable[[Handler], Handler]:
    """Register the decorated function as the one handler of ``command_type`` (a second one: ``ValueError``).

    Example:
        @command_handler(SaveProfile)
        def save_profile(cmd: SaveProfile, profile_uow: ProfileUnitOfWork) -> None: ...
    """

    def decorator(func: Handler) -> Handler:
        if command_type in _COMMAND_HANDLERS:
            raise ValueError(f"Command handler already registered for {command_type.__name__}")
        _COMMAND_HANDLERS[command_type] = func
        return func

    return decorator


def event_handler(event_type: type[Event]) -> Callable[[Handler], Handler]:
    """Register the decorated function as one more handler of ``event_type``."""

    def decorator(func: Handler) -> Handler:
        _EVENT_HANDLERS.setdefault(event_type, []).append(func)
        return func

    return decorator


def get_command_handlers() -> dict[type[Command], Handler]:
    """A copy of the registered command handlers."""
    return dict(_COMMAND_HANDLERS)


def get_event_handlers() -> dict[type[Event], list[Handler]]:
    """A copy of the registered event handlers."""
    return {k: list(v) for k, v in _EVENT_HANDLERS.items()}


def clear_registry() -> None:
    """Forget every handler (tests)."""
    _COMMAND_HANDLERS.clear()
    _EVENT_HANDLERS.clear()
