"""Projects: each checkout of the workspace or worked in by a session, main or worktree, with its sessions."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Query

from charles.app.dependencies import DatabaseDep
from charles.app.projects import list_projects
from charles.interfaces.rest.projects.schemas.projects import ProjectOut

router = APIRouter()


@router.get("")
def get_projects(database: DatabaseDep, days: Annotated[int, Query(ge=1, le=366)] = 30) -> list[ProjectOut]:
    """Each main checkout followed by its worktrees; the cost covers the last ``days`` days."""
    return [ProjectOut.model_validate(p) for p in list_projects(database, days)]
