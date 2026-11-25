"""Repository discovery: the git repositories (and worktrees) found under a set of folders."""

from configparser import ConfigParser
from configparser import Error as ConfigError
from dataclasses import dataclass
from pathlib import Path
import re

MAX_DEPTH = 3
SKIP = {"node_modules", ".venv", "venv", ".git", "__pycache__", ".next", "dist", "build", "target", ".cache"}
_REMOTE_PATH = re.compile(r"^(?:[a-z+]+://[^/]+/|[^@]+@[^:]+:)(?P<path>.+?)(?:\.git)?/?$")


@dataclass(frozen=True)
class Repo:
    """A git repository (or a worktree of one) found in the workspace."""

    path: str
    name: str
    remote: str | None  # e.g. "acme/webshop/frontend"
    worktree: bool = False
    branch: str | None = None  # checked out; None when detached or unreadable


def _own_git_dir(repo: Path) -> Path | None:
    """The git directory of this checkout: ``.git`` itself, or the one a worktree's ``.git`` file points to."""
    dot_git = repo / ".git"
    if dot_git.is_dir():
        return dot_git
    try:
        line = dot_git.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    gitdir = Path(line.removeprefix("gitdir:").strip())
    # git worktree.useRelativePaths: relative to the worktree, not to our cwd
    return gitdir if gitdir.is_absolute() else repo / gitdir


def git_dir(repo: Path) -> tuple[Path, bool]:
    """The directory holding the repository config, and whether ``repo`` is a worktree.

    In a worktree ``.git`` is a file (``gitdir: <main>/.git/worktrees/<name>``) and the
    config lives in the main repository's ``.git``.
    """
    dot_git = repo / ".git"
    own = _own_git_dir(repo)
    if own is None:
        return dot_git, True
    if own == dot_git:
        return dot_git, False
    try:
        return (own / (own / "commondir").read_text(encoding="utf-8").strip()).resolve(), True
    except OSError:
        return own, True


def head_branch(repo: Path) -> str | None:
    """The branch checked out in ``repo``, read from its ``HEAD`` (no subprocess); None when detached or unreadable."""
    own = _own_git_dir(repo)
    if own is None:
        return None
    try:
        head = (own / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    ref = head.removeprefix("ref: ")
    return ref.removeprefix("refs/heads/") if ref != head and ref.startswith("refs/heads/") else None


def remote_path(repo: Path) -> str | None:
    """``group/project`` of the ``origin`` remote, read from the git config (no subprocess)."""
    config = ConfigParser(strict=False, interpolation=None)  # git configs repeat keys (e.g. several fetch lines)
    try:
        config.read(git_dir(repo)[0] / "config", encoding="utf-8")
    except (OSError, ConfigError):
        return None
    url = config.get('remote "origin"', "url", fallback=None)
    match = _REMOTE_PATH.match(url or "")
    return match.group("path") if match else None


def find_repos(folders: list[str]) -> list[Repo]:
    """Git repositories under the folders, up to ``MAX_DEPTH`` levels deep (repos are not descended into)."""
    repos: dict[str, Repo] = {}

    def walk(path: Path, depth: int) -> None:
        if (path / ".git").exists():
            repos[str(path)] = Repo(str(path), path.name, remote_path(path), git_dir(path)[1], head_branch(path))
            return
        if depth >= MAX_DEPTH:
            return
        try:
            children = sorted(
                p for p in path.iterdir() if p.is_dir() and p.name not in SKIP and not p.name.startswith(".")
            )
        except OSError:
            return
        for child in children:
            walk(child, depth + 1)

    for folder in folders:
        walk(Path(folder), 0)
    return sorted(repos.values(), key=lambda r: (r.worktree, r.path))
