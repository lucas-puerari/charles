"""Workspace commands."""

from dataclasses import dataclass

from charles.core.module.domain.commands import Command


@dataclass(frozen=True)
class SetFolders(Command):
    """Replace the workspace folders with these paths, as typed (each must exist inside the home)."""

    folders: tuple[str, ...]


@dataclass(frozen=True)
class SetEditor(Command):
    """Pick the editor local folders open in (``None``: none); ``known`` are the editors Charles knows."""

    editor: str | None
    known: frozenset[str]


@dataclass(frozen=True)
class SetCliEnabled(Command):
    """Turn an agent CLI on or off (the caller checks it is one Charles knows)."""

    cli: str
    enabled: bool
