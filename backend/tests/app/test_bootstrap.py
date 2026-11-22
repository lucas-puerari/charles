"""Bootstrap: handlers from the registry get the dependencies their signatures name."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from charles.app.bootstrap import bootstrap
from charles.core import registry
from charles.core.module.domain.commands import Command
from charles.core.module.domain.events import Event
from charles.core.module.service.unit_of_work import AbstractUnitOfWork


@dataclass
class Greet(Command):
    name: str


@dataclass
class Greeted(Event):
    name: str


class FakeUow(AbstractUnitOfWork):
    def __init__(self) -> None:
        self.pending: list[Event] = []

    def collect_new_events(self) -> list[Event]:
        events, self.pending = self.pending, []
        return events


@pytest.fixture
def handlers() -> Iterator[list[str]]:
    commands, events = registry.get_command_handlers(), registry.get_event_handlers()
    registry.clear_registry()
    log: list[str] = []

    @registry.command_handler(Greet)
    def greet(cmd: Greet, greeting_uow: FakeUow, prefix: str) -> str:
        greeting_uow.pending.append(Greeted(cmd.name))
        return f"{prefix} {cmd.name}"

    @registry.event_handler(Greeted)
    def remember(event: Greeted) -> None:
        log.append(event.name)

    yield log
    registry.clear_registry()
    registry._COMMAND_HANDLERS.update(commands)
    registry._EVENT_HANDLERS.update(events)


def test_injects_units_of_work_and_extra_dependencies(handlers, database):
    bus = bootstrap(database, dependencies={"greeting_uow": FakeUow(), "prefix": "hi"})
    assert bus.handle(Greet("ada")) == "hi ada"
    assert handlers == ["ada"]  # the event raised in the unit of work reached its handler
    assert "greeting_uow" in bus.uows


def test_without_dependencies(database):
    assert bootstrap(database, raise_on_event_error=True).raise_on_event_error is True
    with database.session_factory() as session:  # what units of work open
        assert session.bind is database.engine
