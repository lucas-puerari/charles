"""Workspace read side."""

from sqlalchemy.orm import Session

from charles.modules.workspace.repository import load


def get_folders(session: Session) -> list[str]:
    """Configured workspace folders, in the order they were stored."""
    return load(session).folders


def disabled_clis(session: Session) -> list[str]:
    """The agent CLIs turned off."""
    return load(session).disabled_clis


def editor(session: Session) -> str | None:
    """The editor local folders open in, or ``None``."""
    return load(session).editor
