"""Workspace events."""

from dataclasses import dataclass

from charles.core.module.domain.events import Event


@dataclass(frozen=True)
class FoldersSet(Event):
    """The workspace folders changed: new runs must start inside one of them."""

    folders: tuple[str, ...]


@dataclass(frozen=True)
class CliSet(Event):
    """An agent CLI was turned on or off: read and started again, or never."""

    cli: str
    enabled: bool


@dataclass(frozen=True)
class EditorSet(Event):
    """The editor local folders open in changed (``None``: none, so they are plain text)."""

    editor: str | None
