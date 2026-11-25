"""Workspace schemas."""

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field


class RepoOut(BaseModel):
    """A git repository in the workspace."""

    model_config = ConfigDict(from_attributes=True)

    path: str
    name: str
    remote: str | None
    worktree: bool
    branch: str | None


class WorkspaceOut(BaseModel):
    """Workspace folders and the repositories inside them."""

    folders: list[str]
    repos: list[RepoOut]


class WorkspaceIn(BaseModel):
    """New list of workspace folders."""

    folders: list[str] = Field(max_length=20)


class BrowseOut(BaseModel):
    """A folder and its sub-folders (folder picker)."""

    path: str
    parent: str | None
    dirs: list[str]
    is_repo: bool
