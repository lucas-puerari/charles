"""Domain model base classes."""

from charles.core.module.domain.events import Event
from charles.core.module.domain.model import BaseAggregateRoot


class Thing(BaseAggregateRoot):
    def __init__(self, id: int | None = None) -> None:  # ruff: ignore[builtin-parameter-shadowing]
        super().__init__()
        self.id = id


def test_aggregate_starts_without_events_and_shows_its_id():
    thing = Thing(3)
    assert thing.events == []
    thing.events.append(Event())
    assert repr(thing) == "<Thing 3>"
    assert repr(Thing()) == "<Thing None>"  # no id until the first flush
