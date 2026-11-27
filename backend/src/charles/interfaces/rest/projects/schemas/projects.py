"""Projects schemas: a checkout (main or worktree) and its sessions."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict


class ProjectOut(BaseModel):
    """A checkout and its sessions; ``kind`` is null when the folder is no git checkout now."""

    model_config = ConfigDict(from_attributes=True)

    path: str
    name: str
    kind: Literal["main", "worktree"] | None
    main: str | None
    remote: str | None
    branch: str | None
    in_workspace: bool
    sessions: int
    running: int
    needs_you: int
    last_activity: datetime | None
    cost: float
