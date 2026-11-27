"""Terminal route: tmux's status, checked now (Preferences, Workspace). Charles needs it to run agents."""

from fastapi import APIRouter

from charles.integrations.tmux import client as tmux
from charles.interfaces.rest.terminal.schemas.terminal import TerminalStatusOut

router = APIRouter()


@router.get("")
def terminal_status() -> TerminalStatusOut:
    """The tmux install, its version, whether Charles can use it, and its live terminals."""
    found = tmux.status()
    return TerminalStatusOut(
        installed=found.path is not None,
        path=found.path,
        version=found.version,
        min_version=".".join(map(str, tmux.MIN_VERSION)),
        supported=found.supported,
        ready=found.supported,
        terminals=found.terminals,
    )
