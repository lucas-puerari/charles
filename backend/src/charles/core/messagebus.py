"""Message bus: commands go to their one handler, events to all of theirs, cascading on new events."""

from collections.abc import Callable
import logging
from typing import Any

from charles.core.exceptions import BaseError
from charles.core.exceptions import DomainValidationError
from charles.core.module.domain.commands import Command
from charles.core.module.domain.events import Event
from charles.core.module.service.unit_of_work import AbstractUnitOfWork
from charles.core.types import Message

logger = logging.getLogger(__name__)

type BoundHandler = Callable[[Any], Any]


class MessageBus:
    """Dispatch messages to handlers already bound to their dependencies (see ``charles.app.bootstrap``)."""

    def __init__(
        self,
        *,
        uows: dict[str, AbstractUnitOfWork],
        event_handlers: dict[type[Event], list[BoundHandler]],
        command_handlers: dict[type[Command], BoundHandler],
        raise_on_event_error: bool = False,
    ) -> None:
        """Keep the units of work (whose events cascade) and the handler maps."""
        self.uows = uows
        self.event_handlers = event_handlers
        self.command_handlers = command_handlers
        self.raise_on_event_error = raise_on_event_error

    def handle(self, message: Message) -> Any:  # ruff: ignore[any-type]
        """Dispatch ``message``, then every event its handlers raised, until none is left.

        Returns:
            What the command's handler returned (e.g. the id it created); ``None`` for an event.

        Raises:
            DomainValidationError: ``message`` is neither a command nor an event.
        """
        if not isinstance(message, Command | Event):
            raise DomainValidationError(f"{message!r} is not an Event or a Command")
        result = self._handle_command(message) if isinstance(message, Command) else None
        queue: list[Message] = [message] if isinstance(message, Event) else self._collect()
        while queue:
            event = queue.pop(0)
            assert isinstance(event, Event)  # ruff: ignore[assert] - only events are ever queued
            queue.extend(self._handle_event(event))
        return result

    def _handle_command(self, command: Command) -> Any:  # ruff: ignore[any-type]
        """Run the command's handler; errors are logged and re-raised.

        Raises:
            KeyError: No handler is registered for the command.
        """
        handler = self.command_handlers.get(type(command))
        if handler is None:
            raise KeyError(f"No handler registered for {type(command).__name__}")
        try:
            return handler(command)
        except BaseError as error:  # an expected refusal (bad input, missing, not allowed): the caller reports it
            logger.debug("Command %s refused: %s", command, error.message)
            raise
        except Exception:
            logger.exception("Error handling command %s", command)
            raise

    def _handle_event(self, event: Event) -> list[Message]:
        """Run every handler of the event: a failing one is logged and skipped unless configured to raise."""
        raised: list[Message] = []
        for handler in self.event_handlers.get(type(event), []):
            try:
                handler(event)
            except Exception:
                logger.exception("Error handling event %s with %s", event, handler)
                if self.raise_on_event_error:
                    raise
            raised.extend(self._collect())
        return raised

    def _collect(self) -> list[Message]:
        """Drain the new events of every unit of work."""
        return [e for uow in self.uows.values() for e in uow.collect_new_events()]
