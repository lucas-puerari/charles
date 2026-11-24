"""Git schemas: git as Settings shows it."""

from pydantic import BaseModel


class GitStatusOut(BaseModel):
    """git on this machine and whether Charles can use it.

    ``ready``: installed in a supported version. Runs of a git project need it for their worktree.
    """

    installed: bool
    path: str | None
    version: str | None
    min_version: str
    supported: bool
    ready: bool
