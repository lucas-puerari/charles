"""Git route: git's status, checked now (Preferences, Workspace). Runs of a git project need it."""

from fastapi import APIRouter

from charles.integrations.git import status as git
from charles.interfaces.rest.git.schemas.git import GitStatusOut

router = APIRouter()


@router.get("")
def git_status() -> GitStatusOut:
    """The git install, its version and whether Charles can use it."""
    found = git.status()
    return GitStatusOut(
        installed=found.path is not None,
        path=found.path,
        version=found.version,
        min_version=".".join(map(str, git.MIN_VERSION)),
        supported=found.supported,
        ready=found.supported,
    )
