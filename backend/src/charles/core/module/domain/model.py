"""Domain model base classes.

Unlike lcs-template, identities are the integer primary keys SQLite assigns on flush (the schema predates the
modules), and there is no publication status: equality and hashing stay the default object identity, which is
what SQLAlchemy's identity map expects of mapped classes.
"""

from typing import Any
from typing import ClassVar

from charles.core.module.domain.events import Event


class BaseModel:
    """Base class for domain models; subclasses name their primary-key attribute in ``_id_field``."""

    _id_field: ClassVar[str] = "id"

    @property
    def _id(self) -> Any:  # ruff: ignore[any-type]
        """Value of the primary key named by ``_id_field`` (``None`` until the first flush)."""
        return getattr(self, self._id_field, None)

    def __repr__(self) -> str:
        """Render as ``<ClassName id>``."""
        return f"<{self.__class__.__name__} {self._id}>"


class BaseAggregateRoot(BaseModel):
    """Aggregate root: keeps its invariants and records the domain events of its changes.

    ``events`` is drained by the Unit of Work after each handler; mappers reset it on load
    (see ``charles.database.orm.helpers.mapping.register_aggregate_load_event``).
    """

    events: list[Event]

    def __init__(self) -> None:
        """Start with no pending events."""
        self.events = []
