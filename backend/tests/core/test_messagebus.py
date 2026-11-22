"""MessageBus: one handler per command, every handler per event, cascading events."""

from dataclasses import dataclass
import logging

import pytest

from charles.core.exceptions import DomainValidationError
from charles.core.messagebus import MessageBus
from charles.core.module.domain.commands import Command
from charles.core.module.domain.events import Event


@dataclass
class Rename(Command):
    name: str


@dataclass
class Renamed(Event):
    name: str


@dataclass
class Announced(Event):
    name: str


class FakeUow:
    """A unit of work that hands out the events queued in it."""

    def __init__(self) -> None:
        self.pending: list[Event] = []

    def collect_new_events(self) -> list[Event]:
        events, self.pending = self.pending, []
        return events


def bus_with(uow: FakeUow, log: list[str], *, raise_on_event_error: bool = False) -> MessageBus:
    def rename(cmd: Rename) -> int:
        log.append(f"rename {cmd.name}")
        uow.pending.append(Renamed(cmd.name))
        return 7

    def on_renamed(event: Renamed) -> None:
        log.append(f"renamed {event.name}")
        uow.pending.append(Announced(event.name))

    def failing(event: Renamed) -> None:
        raise RuntimeError("boom")

    def on_announced(event: Announced) -> None:
        log.append(f"announced {event.name}")

    return MessageBus(
        uows={"uow": uow},  # type: ignore[dict-item]
        command_handlers={Rename: rename},
        event_handlers={Renamed: [failing, on_renamed], Announced: [on_announced]},
        raise_on_event_error=raise_on_event_error,
    )


def test_command_returns_its_result_and_cascades_events_past_a_failing_handler(caplog):
    log: list[str] = []
    with caplog.at_level(logging.ERROR):
        assert bus_with(FakeUow(), log).handle(Rename("a")) == 7
    assert log == ["rename a", "renamed a", "announced a"]
    assert "Error handling event" in caplog.text


def test_event_dispatch_and_raise_on_event_error():
    log: list[str] = []
    assert bus_with(FakeUow(), log).handle(Announced("b")) is None
    assert log == ["announced b"]
    with pytest.raises(RuntimeError, match="boom"):
        bus_with(FakeUow(), [], raise_on_event_error=True).handle(Renamed("c"))


def test_rejects_unknown_messages_and_commands_without_handler(caplog):
    bus = bus_with(FakeUow(), [])
    with pytest.raises(DomainValidationError):
        bus.handle("not a message")  # type: ignore[arg-type]

    class Orphan(Command):
        pass

    with pytest.raises(KeyError, match="Orphan"):
        bus.handle(Orphan())


def test_command_errors_are_logged_and_raised(caplog):
    def broken(cmd: Rename) -> None:
        raise ValueError("bad")

    bus = MessageBus(uows={}, command_handlers={Rename: broken}, event_handlers={})
    with caplog.at_level(logging.ERROR), pytest.raises(ValueError, match="bad"):
        bus.handle(Rename("x"))
    assert "Error handling command" in caplog.text


def test_domain_refusals_are_not_logged_as_errors(caplog):
    def refuse(cmd: Rename) -> None:
        raise DomainValidationError("bad name")

    bus = MessageBus(uows={}, command_handlers={Rename: refuse}, event_handlers={})
    with caplog.at_level(logging.DEBUG), pytest.raises(DomainValidationError):
        bus.handle(Rename("x"))
    assert [r.levelno for r in caplog.records] == [logging.DEBUG]
