"""Workspace command handlers."""

from charles.core.registry import command_handler
from charles.modules.workspace.domain.commands import SetCliEnabled
from charles.modules.workspace.domain.commands import SetFolders
from charles.modules.workspace.domain.folders import normalize
from charles.modules.workspace.service.unit_of_work import WorkspaceUnitOfWork


@command_handler(SetFolders)
def set_folders(cmd: SetFolders, workspace_uow: WorkspaceUnitOfWork) -> None:
    """Validate each folder on disk, then store them (deduplicated, nested ones kept once)."""
    paths = [normalize(raw) for raw in cmd.folders]
    with workspace_uow:
        workspace = workspace_uow.repository.get()
        workspace.set_folders(paths)
        workspace_uow.repository.save(workspace)
        workspace_uow.commit()


@command_handler(SetCliEnabled)
def set_cli_enabled(cmd: SetCliEnabled, workspace_uow: WorkspaceUnitOfWork) -> None:
    """Store whether an agent CLI is on."""
    with workspace_uow:
        workspace = workspace_uow.repository.get()
        workspace.set_cli(cmd.cli, enabled=cmd.enabled)
        workspace_uow.repository.save(workspace)
        workspace_uow.commit()
