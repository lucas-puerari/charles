"""Handler registry."""

from collections.abc import Iterator

import pytest

from charles.core import registry
from charles.core.module.domain.commands import Command
from charles.core.module.domain.events import Event


class Ping(Command):
    pass


class Pinged(Event):
    pass


@pytest.fixture
def clean_registry() -> Iterator[None]:
    """Run with an empty registry and put the real handlers back afterwards."""
    commands, events = registry.get_command_handlers(), registry.get_event_handlers()
    registry.clear_registry()
    yield
    registry.clear_registry()
    registry._COMMAND_HANDLERS.update(commands)
    registry._EVENT_HANDLERS.update(events)


def test_registers_one_command_handler_and_many_event_handlers(clean_registry):
    @registry.command_handler(Ping)
    def ping(cmd: Ping) -> None: ...

    @registry.event_handler(Pinged)
    def first(event: Pinged) -> None: ...

    @registry.event_handler(Pinged)
    def second(event: Pinged) -> None: ...

    assert registry.get_command_handlers() == {Ping: ping}
    assert registry.get_event_handlers() == {Pinged: [first, second]}
    with pytest.raises(ValueError, match="already registered for Ping"):
        registry.command_handler(Ping)(ping)
    registry.get_event_handlers()[Pinged].clear()  # a copy: the registry keeps its handlers
    assert registry.get_event_handlers()[Pinged] == [first, second]
