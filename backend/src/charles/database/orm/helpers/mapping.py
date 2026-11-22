"""Mapping helpers for aggregate roots."""

from sqlalchemy import event

from charles.core.module.domain.model import BaseAggregateRoot


def register_aggregate_load_event(aggregate_class: type[BaseAggregateRoot]) -> None:
    """Give aggregates loaded from the database an empty ``events`` list (SQLAlchemy skips ``__init__``).

    Call once per aggregate root, after ``map_imperatively``.
    """

    @event.listens_for(aggregate_class, "load")
    def on_load(target: BaseAggregateRoot, _context: object) -> None:
        target.events = []
