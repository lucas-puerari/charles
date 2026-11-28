"""Projects schemas: a checkout (main or worktree) or a workspace folder, and its sessions."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict


class ProjectOut(BaseModel):
    """A checkout, a workspace folder or another folder sessions ran in (``folder``, or ``missing`` once gone)."""

    model_config = ConfigDict(from_attributes=True)

    path: str
    name: str
    kind: Literal["main", "worktree", "workspace", "folder", "missing"]
    main: str | None
    remote: str | None
    branch: str | None
    in_workspace: bool
    sessions: int
    running: int
    needs_you: int
    last_activity: datetime | None
    cost: float
