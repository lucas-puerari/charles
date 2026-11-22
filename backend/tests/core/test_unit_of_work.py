"""Repository and Unit of Work over a throwaway imperative mapping (its own registry, not the app's)."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Column
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import Table
from sqlalchemy import create_engine
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm import registry
from sqlalchemy.orm import sessionmaker

from charles.core.messagebus import MessageBus
from charles.core.module.domain.commands import Command
from charles.core.module.domain.events import Event
from charles.core.module.domain.model import BaseAggregateRoot
from charles.core.module.service.unit_of_work import AbstractUnitOfWork
from charles.core.module.service.unit_of_work import GenericSqlAlchemyUnitOfWork
from charles.core.module.service.unit_of_work import GenericUnitOfWork
from charles.core.repository import AbstractRepository
from charles.database.orm.helpers.mapping import register_aggregate_load_event


class Named(Event):
    def __init__(self, name: str) -> None:
        self.name = name


class Note(BaseAggregateRoot):
    id: int | None

    def __init__(self, text: str) -> None:
        super().__init__()
        self.id = None
        self.text = text
        self.events.append(Named(text))


local = registry()
note_table = Table("note", local.metadata, Column("id", Integer, primary_key=True), Column("text", String))
local.map_imperatively(Note, note_table)
register_aggregate_load_event(Note)


class NoteRepository(AbstractRepository[Note]):
    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session

    def _get_all(self) -> list[Note]:
        return list(self.session.scalars(select(Note)))

    def _get_by_id(self, entity_id: int) -> Note | None:
        return self.session.get(Note, entity_id)

    def _add(self, entity: Note) -> None:
        self.session.add(entity)

    def _delete(self, entity: Note) -> None:
        self.session.delete(entity)


class NoteUnitOfWork(GenericSqlAlchemyUnitOfWork[Note, NoteRepository]):
    repository_class = NoteRepository


@pytest.fixture
def factory() -> Iterator[sessionmaker[Session]]:
    engine = create_engine("sqlite://")
    local.metadata.create_all(engine)
    yield sessionmaker(engine, expire_on_commit=False)
    engine.dispose()


def test_commit_persists_and_events_are_collected_once(factory):
    uow = NoteUnitOfWork(factory)
    with uow:
        note = Note("first")
        uow.repository.add(note)
        uow.commit()
    assert [e.name for e in uow.collect_new_events()] == ["first"]  # type: ignore[attr-defined]
    assert uow.collect_new_events() == []
    with uow:
        loaded = uow.repository.get_by_id(note.id)  # type: ignore[arg-type]
        assert loaded is not None
        assert loaded.events == []  # reset on load: SQLAlchemy does not call __init__
        assert uow.repository.get_by_id(999) is None
        assert [n.text for n in uow.repository.get_all()] == ["first"]
        uow.repository.delete(loaded)
        uow.commit()
    with uow:
        assert uow.repository.get_all() == []


def test_leaving_without_commit_rolls_back(factory):
    uow = NoteUnitOfWork(factory)
    with uow:
        note = Note("draft")
        uow.repository.add(note)
    assert note.events == []
    assert uow.repository.seen == {}
    assert uow.collect_new_events() == []
    with uow:
        assert uow.repository.get_all() == []


def test_failed_command_does_not_publish_rolled_back_events(factory):
    @dataclass
    class Create(Command):
        name: str
        fail: bool = False

    uow = NoteUnitOfWork(factory)
    dispatched: list[str] = []

    def create(command: Create) -> None:
        with uow:
            uow.repository.add(Note(command.name))
            if command.fail:
                raise ValueError("failed")
            uow.commit()

    bus = MessageBus(
        uows={"notes": uow},
        command_handlers={Create: create},
        event_handlers={Named: [lambda event: dispatched.append(event.name)]},
    )
    with pytest.raises(ValueError, match="failed"):
        bus.handle(Create("rolled back", fail=True))
    bus.handle(Create("committed"))
    assert dispatched == ["committed"]


def test_explicit_rollback_discards_tracked_events(factory):
    uow = NoteUnitOfWork(factory)
    with uow:
        note = Note("draft")
        uow.repository.add(note)
        uow.rollback()
        assert note.events == []
        assert uow.repository.seen == {}
    assert uow.collect_new_events() == []


def test_abstract_and_unbound_units_of_work():
    class Bare(GenericUnitOfWork[Note, NoteRepository]):
        pass

    assert Bare().collect_new_events() == []  # no repository yet
    bare = Bare()
    bare.session = Session()
    bare.rollback()  # no repository yet
    bare.session.close()
    with pytest.raises(NotImplementedError), AbstractUnitOfWork():
        pass
    with pytest.raises(NotImplementedError):
        AbstractUnitOfWork().collect_new_events()
