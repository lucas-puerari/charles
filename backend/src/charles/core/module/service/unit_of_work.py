"""Unit of Work: the transaction boundary of a command, and the collector of its domain events.

Synchronous, unlike lcs-template: Charles runs on SQLite from request handlers and worker threads.
"""

from collections.abc import Callable
from types import TracebackType
from typing import Self

from sqlalchemy.orm import Session
from sqlalchemy.orm import sessionmaker

from charles.core.module.domain.events import Event
from charles.core.module.domain.model import BaseAggregateRoot
from charles.core.repository import BaseRepository


class AbstractUnitOfWork:
    """A transaction: ``with uow: ...; uow.commit()``. Leaving without committing rolls back."""

    session: Session

    def __enter__(self) -> Self:
        """Open the transaction; concrete subclasses override it."""
        raise NotImplementedError

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Roll back uncommitted changes and close the session, leaving committed events available."""
        if not getattr(self, "_committed", False):
            self.rollback()
        self.session.close()

    def collect_new_events(self) -> list[Event]:
        """The domain events raised since the last collection; concrete subclasses override it."""
        raise NotImplementedError

    def commit(self) -> None:
        """Commit the transaction."""
        self.session.commit()
        self._committed = True

    def rollback(self) -> None:
        """Discard uncommitted changes."""
        self.session.rollback()
        self._committed = False


class GenericUnitOfWork[T: BaseAggregateRoot, R: BaseRepository](AbstractUnitOfWork):  # type: ignore[type-arg]
    """Unit of Work over one repository: collects the events of the aggregates it handed out."""

    repository: R

    def rollback(self) -> None:
        """Discard the events of every tracked aggregate along with the transaction."""
        super().rollback()
        repository: R | None = getattr(self, "repository", None)
        if repository is not None:
            for entity in repository.seen.values():
                entity.events.clear()
            repository.seen.clear()

    def collect_new_events(self) -> list[Event]:
        """Drain the pending events of every tracked aggregate."""
        repository: R | None = getattr(self, "repository", None)
        if repository is None:
            return []
        events: list[Event] = []
        for entity in repository.seen.values():
            events.extend(entity.events)
            entity.events.clear()
        return events


class GenericSqlAlchemyUnitOfWork[T: BaseAggregateRoot, R: BaseRepository](  # type: ignore[type-arg]
    GenericUnitOfWork[T, R]
):
    """SQLAlchemy Unit of Work: a fresh session and repository on every ``with``."""

    repository_class: Callable[[Session], R]

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        """Keep the factory that opens a session on each entry."""
        self.session_factory = session_factory

    def __enter__(self) -> Self:
        """Open a session and bind a fresh repository to it."""
        self.session = self.session_factory()
        self.repository = self.repository_class(self.session)
        self._committed = False
        return self
