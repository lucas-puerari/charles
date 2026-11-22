"""Workspace routes: the folders where sessions are started, the repositories found in them, and the folder picker."""

from fastapi import APIRouter

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.integrations.git.repos import find_repos
from charles.interfaces.rest.workspace.schemas.workspace import BrowseOut
from charles.interfaces.rest.workspace.schemas.workspace import RepoOut
from charles.interfaces.rest.workspace.schemas.workspace import WorkspaceIn
from charles.interfaces.rest.workspace.schemas.workspace import WorkspaceOut
from charles.modules.workspace import views
from charles.modules.workspace.domain import folders
from charles.modules.workspace.domain.commands import SetFolders

router = APIRouter()


def _out(folders: list[str]) -> WorkspaceOut:
    return WorkspaceOut(folders=folders, repos=[RepoOut.model_validate(r) for r in find_repos(folders)])


@router.get("")
def get_workspace(database: DatabaseDep) -> WorkspaceOut:
    """Configured folders and detected repositories."""
    with database.session() as session:
        folders = views.get_folders(session)
    return _out(folders)


@router.put("")
def put_workspace(body: WorkspaceIn, bus: MessageBusDep, database: DatabaseDep) -> WorkspaceOut:
    """Replace the workspace folders (each must exist inside your home)."""
    bus.handle(SetFolders(folders=tuple(body.folders)))
    with database.session() as session:
        folders = views.get_folders(session)
    return _out(folders)


@router.get("/browse")
def browse(path: str = "~") -> BrowseOut:
    """Sub-folders of ``path`` (inside your home) for the folder picker."""
    return BrowseOut.model_validate(folders.browse(path))
