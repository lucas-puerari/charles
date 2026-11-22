"""Sentinel types and the message union shared across the core layer."""

from typing import Self

from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema
from pydantic_core import core_schema

from charles.core.module.domain.commands import Command
from charles.core.module.domain.events import Event


class UnchangedType:
    """Singleton sentinel telling "not provided" apart from ``None`` in partial updates."""

    _instance: "UnchangedType | None" = None

    def __new__(cls) -> Self:
        """Return the one instance."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance  # type: ignore[return-value]

    def __repr__(self) -> str:
        """Render as the bare ``Unchanged`` used in signatures."""
        return "Unchanged"

    @classmethod
    def __get_pydantic_core_schema__(  # ruff: ignore[bad-dunder-method-name] - Pydantic hook
        cls, _source: type, _handler: GetCoreSchemaHandler
    ) -> CoreSchema:
        """Validate against the singleton itself, so Pydantic models can default to it."""
        return core_schema.is_instance_schema(cls, cls_repr="UnchangedType")


Unchanged = UnchangedType()

type Message = Command | Event
