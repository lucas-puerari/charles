"""Workspace repository: the aggregate kept as one JSON value in the ``setting`` key/value table."""

from typing import Any

from sqlalchemy import insert
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.orm import Session

from charles.core.repository import BaseRepository
from charles.database.orm.tables.setting import setting_table
from charles.modules.workspace.domain.model import Workspace


def load(session: Session) -> Workspace:
    """The stored workspace, empty when never set (not tracked: for reads)."""
    value: dict[str, Any] = (
        session.scalar(select(setting_table.c.value).where(setting_table.c.key == Workspace.key)) or {}
    )
    return Workspace(
        folders=value.get("folders") or [],
        disabled_clis=value.get("disabled_clis") or [],
        editor=value.get("editor"),
    )


class WorkspaceRepository(BaseRepository[Workspace]):
    """Load and store the one workspace."""

    def __init__(self, session: Session) -> None:
        """Work in ``session``."""
        super().__init__()
        self.session = session

    def get(self) -> Workspace:
        """The workspace (empty when never set), tracked for its events."""
        return self._track(load(self.session))

    def save(self, workspace: Workspace) -> None:
        """Write the workspace's folders, disabled CLIs and editor to its row, creating it the first time."""
        value = {
            "folders": list(workspace.folders),
            "disabled_clis": list(workspace.disabled_clis),
            "editor": workspace.editor,
        }
        exists = self.session.scalar(select(setting_table.c.key).where(setting_table.c.key == Workspace.key))
        if exists is None:
            self.session.execute(insert(setting_table).values(key=Workspace.key, value=value))
        else:
            self.session.execute(update(setting_table).where(setting_table.c.key == Workspace.key).values(value=value))
        self._track(workspace)
