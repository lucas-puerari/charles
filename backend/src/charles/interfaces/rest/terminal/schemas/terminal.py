"""Terminal schemas: tmux as Settings shows it."""

from pydantic import BaseModel


class TerminalStatusOut(BaseModel):
    """tmux on this machine and whether Charles uses it.

    ``ready``: installed in a supported version. Charles needs it: every run goes in a terminal the console can answer.
    """

    installed: bool
    path: str | None
    version: str | None
    min_version: str
    supported: bool
    ready: bool
    terminals: int
