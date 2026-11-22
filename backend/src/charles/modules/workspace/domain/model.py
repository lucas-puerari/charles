"""Workspace aggregate: what Charles may use on this machine (Settings, System and CLIs).

The folders where sessions may be started and the agent CLIs turned off.
"""

from pathlib import Path
from typing import ClassVar

from charles.core.module.domain.model import BaseAggregateRoot
from charles.modules.workspace.domain.events import CliSet
from charles.modules.workspace.domain.events import FoldersSet


class Workspace(BaseAggregateRoot):
    """``folders``: absolute paths of the workspace folders, none inside another.

    ``disabled_clis``: agent CLIs turned off: their files are never read and Charles never starts them.

    There is one workspace: its identity is its key in the ``setting`` table.
    """

    _id_field: ClassVar[str] = "key"
    key: ClassVar[str] = "workspace"

    def __init__(self, folders: list[str] | None = None, *, disabled_clis: list[str] | None = None) -> None:
        """A workspace as stored (empty when never set); use :meth:`set_folders` for input."""
        super().__init__()
        self.folders: list[str] = list(folders or [])
        self.disabled_clis: list[str] = sorted(set(disabled_clis or []))

    def set_cli(self, cli: str, *, enabled: bool) -> None:
        """Turn an agent CLI on or off; records :class:`CliSet`."""
        disabled = set(self.disabled_clis)
        if enabled:
            disabled.discard(cli)
        else:
            disabled.add(cli)
        self.disabled_clis = sorted(disabled)
        self.events.append(CliSet(cli=cli, enabled=enabled))

    def set_folders(self, paths: list[Path]) -> None:
        """Keep each folder once, dropping those inside another, and record :class:`FoldersSet`.

        ``paths`` are already resolved, existing folders (see ``folders.normalize``).
        A folder that contains earlier ones takes the position of the first such folder.
        """
        kept: list[Path] = []
        for path in paths:
            if any(path == p or path.is_relative_to(p) for p in kept):
                continue
            position = next((i for i, p in enumerate(kept) if p.is_relative_to(path)), len(kept))
            kept = [p for p in kept if not p.is_relative_to(path)]
            kept.insert(position, path)
        self.folders = [str(p) for p in kept]
        self.events.append(FoldersSet(folders=tuple(self.folders)))

    def __eq__(self, other: object) -> bool:
        """Workspaces are values: equal when their folders and disabled CLIs are."""
        return isinstance(other, Workspace) and self._value() == other._value()

    def __hash__(self) -> int:
        """Hash of the folders and disabled CLIs."""
        return hash(self._value())

    def _value(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        return tuple(self.folders), tuple(self.disabled_clis)
