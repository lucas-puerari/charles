"""Repository base class: collection-like access to one aggregate type."""

from abc import ABC
from abc import abstractmethod


class BaseRepository[T]:
    """Keeps every aggregate it hands out, so the Unit of Work can collect their events.

    ``seen`` is keyed by object identity rather than primary key: a new aggregate has no id until the
    session flushes it. Repositories of aggregates that are not one row per entity (e.g. a value kept in
    the ``setting`` key/value table) extend this directly with their own methods.
    """

    def __init__(self) -> None:
        """Start with an empty identity map."""
        self.seen: dict[int, T] = {}

    def _track(self, entity: T) -> T:
        self.seen[id(entity)] = entity
        return entity


class AbstractRepository[T](BaseRepository[T], ABC):
    """Collection-like repository of an aggregate mapped one row per entity."""

    id_not_found_message = "Entity with ID {entity_id} not found."

    @abstractmethod
    def _get_all(self) -> list[T]:
        raise NotImplementedError

    @abstractmethod
    def _get_by_id(self, entity_id: int) -> T | None:
        raise NotImplementedError

    @abstractmethod
    def _add(self, entity: T) -> None:
        raise NotImplementedError

    @abstractmethod
    def _delete(self, entity: T) -> None:
        raise NotImplementedError

    def get_all(self) -> list[T]:
        """Every aggregate, tracked."""
        return [self._track(e) for e in self._get_all()]

    def get_by_id(self, entity_id: int) -> T | None:
        """The aggregate with this id (tracked), or ``None``."""
        entity = self._get_by_id(entity_id)
        return None if entity is None else self._track(entity)

    def add(self, entity: T) -> None:
        """Add a new aggregate, tracked."""
        self._add(entity)
        self._track(entity)

    def delete(self, entity: T) -> None:
        """Delete an aggregate; it stays tracked until the Unit of Work collects its events."""
        self._delete(entity)
        self._track(entity)
