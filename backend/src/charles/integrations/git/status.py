"""git on this machine, as Settings shows it: run worktrees need it (``git worktree add``)."""

from dataclasses import dataclass
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]

# ``git worktree`` came with git 2.5: every run of a git project works in its own worktree.
MIN_VERSION = (2, 5)
TIMEOUT_S = 10


@dataclass(frozen=True)
class Status:
    """git on this machine: where, which version, and whether Charles can use it."""

    path: str | None
    version: str | None
    supported: bool


def version() -> tuple[str, tuple[int, int]] | None:
    """``("git version 2.47.1", (2, 47))``, or ``None`` when git cannot say (missing, failing, unreadable output)."""
    try:
        out = subprocess.run(
            ["git", "--version"],  # ruff: ignore[start-process-with-partial-path] - found on PATH, as tmux
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    text = out.stdout.strip()
    match = re.search(r"(\d+)\.(\d+)", text)
    return (text, (int(match.group(1)), int(match.group(2)))) if match else None


def status() -> Status:
    """What Settings shows: git installed, its version, and at least ``MIN_VERSION``."""
    path = shutil.which("git")
    found = version() if path else None
    return Status(
        path=path,
        version=found[0] if found else None,
        supported=found is not None and found[1] >= MIN_VERSION,
    )
