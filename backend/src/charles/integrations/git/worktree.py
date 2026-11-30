"""The git worktree a run works in: created before it starts, removed after it ends when nothing would be lost."""

import logging
from pathlib import Path
import re
import subprocess  # ruff: ignore[suspicious-subprocess-import]

from charles.core.exceptions import InvalidOperationError

log = logging.getLogger(__name__)

# Per-repository folder for Charles's files (run worktrees). Ignore it in the global gitignore (`.charles/`).
CHARLES_DIR = ".charles"
_RUN_DIR = re.compile(r"run-(\d+)")


def _git(*args: str, cwd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60, check=False)  # ruff: ignore[subprocess-without-shell-equals-true, start-process-with-partial-path]


def _failed(exc: subprocess.TimeoutExpired | OSError) -> str:
    """What a hung git call (``git <command> timed out``) or one that cannot run (not on PATH, permissions) becomes."""
    if isinstance(exc, subprocess.TimeoutExpired):
        return f"git {exc.cmd[1]} timed out"
    return f"git could not run ({exc})"


def run_branch(run_id: int) -> str:
    """The branch a run's worktree starts on."""
    return f"charles/run-{run_id}"


def prepare_workdir(run_id: int, project_dir: str, worktree_path: str | None) -> str:
    """Dedicated worktree for git projects, in ``<repo>/.charles/worktrees/``; the project dir otherwise.

    A run that resumes a session comes with the folder that session lives in (``worktree_path``), and runs there.

    Raises:
        InvalidOperationError: ``git worktree add`` failed, git timed out or is not installed (never taken for
            "not a git project").
    """
    if worktree_path and Path(worktree_path).is_dir():
        return worktree_path
    try:
        return _prepare(run_id, project_dir)
    except FileNotFoundError as exc:
        raise InvalidOperationError("git is not installed: install it (Preferences, Workspace, Git)") from exc
    except subprocess.TimeoutExpired as exc:
        raise InvalidOperationError(_failed(exc)) from exc


def _prepare(run_id: int, project_dir: str) -> str:
    top = _git("rev-parse", "--show-toplevel", cwd=project_dir)
    if top.returncode != 0:
        return project_dir
    root = Path(top.stdout.strip())
    # The project's folder inside the repository ("frontend/" for <repo>/frontend; empty at the top).
    prefix = _git("rev-parse", "--show-prefix", cwd=project_dir).stdout.strip()
    worktree = root / CHARLES_DIR / "worktrees" / f"run-{run_id}"
    if not worktree.exists():
        added = _git("worktree", "add", str(worktree), "-b", run_branch(run_id), cwd=str(root))
        if added.returncode != 0:
            raise InvalidOperationError(f"git worktree add failed: {added.stderr.strip()[:300]}")
    # The run works in the project's own folder of the worktree, never in the repository above it.
    workdir = worktree / prefix
    workdir.mkdir(parents=True, exist_ok=True)  # a project folder with nothing committed yet
    return str(workdir)


def repository_root(folder: str | Path) -> Path | None:
    """The main checkout of the repository holding ``folder`` (from a worktree too); ``folder`` itself outside git.

    ``None`` when git times out or cannot run.
    """
    try:
        common = _git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=str(folder))
        if common.returncode != 0:
            return Path(folder)  # not a git repository
        git_dir = Path(common.stdout.strip())
        if git_dir.name == ".git":
            return git_dir.parent
        # A submodule's or a bare repository's git folder is not inside a checkout: the checkout's own top.
        top = _git("rev-parse", "--show-toplevel", cwd=str(folder))
        return Path(top.stdout.strip()) if top.returncode == 0 else Path(folder)
    except (subprocess.TimeoutExpired, OSError) as exc:
        log.warning("finding the repository of %s: %s", folder, _failed(exc))
        return None


def run_worktree(workdir: str | Path) -> tuple[Path, int] | None:
    """The run worktree (``.charles/worktrees/run-<id>``) holding ``workdir``, and that run's id; ``None`` outside one.

    A run of a project in a subfolder of its repository works in that subfolder of the worktree.
    """
    for folder in (Path(workdir), *Path(workdir).parents):
        match = _RUN_DIR.fullmatch(folder.name)
        if match and folder.parent.name == "worktrees" and folder.parent.parent.name == CHARLES_DIR:
            return folder, int(match.group(1))
    return None


def _contained_elsewhere(rev: str, own: str, cwd: str) -> bool:
    """Is ``rev`` reachable from a ref other than ``own`` (a local or remote branch, a tag)?"""
    refs = _git("for-each-ref", "--contains", rev, "--format=%(refname)", cwd=cwd)
    return refs.returncode == 0 and any(r and r != own for r in refs.stdout.splitlines())


def remove_worktree(run_id: int, workdir: str, project_dir: str) -> str | None:
    """Remove a finished run's worktree when nothing would be lost; a note for the run's result.

    Kept when it has uncommitted or untracked changes, or commits no branch holds (a detached HEAD).
    The run's own branch goes too when another ref holds its commits (pushed, or never moved);
    otherwise it stays, so unpushed commits survive the worktree. Never raises: when git times out or cannot run,
    what is left stays.
    """
    if workdir == project_dir or not Path(workdir).exists():
        return None  # not a git project, or already gone
    # A run that resumed a session works in the worktree of the run that started it: that run owns the branch.
    # The worktree is removed whole, whichever folder of it the run worked in.
    found = run_worktree(workdir)
    if found:
        workdir, run_id = str(found[0]), found[1]
    elif owner := _RUN_DIR.fullmatch(Path(workdir).name):
        run_id = int(owner.group(1))
    branch = run_branch(run_id)
    try:
        return _remove(workdir, project_dir, branch)
    except (subprocess.TimeoutExpired, OSError) as exc:
        log.warning("cleaning up %s: %s", workdir, _failed(exc))
        if Path(workdir).exists():
            return f"Worktree kept at {workdir}: {_failed(exc)}."
        return f"Worktree removed; branch {branch} kept: {_failed(exc)}."


def _remove(workdir: str, project_dir: str, branch: str) -> str:
    own = f"refs/heads/{branch}"
    status = _git("status", "--porcelain", cwd=workdir)
    if status.returncode != 0 or status.stdout.strip():
        return f"Worktree kept at {workdir}: uncommitted changes."
    on_own = _git("merge-base", "--is-ancestor", "HEAD", own, cwd=workdir).returncode == 0
    if not on_own and not _contained_elsewhere("HEAD", own, workdir):
        return f"Worktree kept at {workdir}: commits not on any branch."
    removed = _git("worktree", "remove", workdir, cwd=project_dir)
    if removed.returncode != 0:
        log.warning("git worktree remove %s failed: %s", workdir, removed.stderr.strip())
        return f"Worktree kept at {workdir}: {removed.stderr.strip()[:200]}"
    if _contained_elsewhere(own, own, project_dir):
        _git("branch", "-D", branch, cwd=project_dir)
        return "Worktree removed."
    return f"Worktree removed; branch {branch} kept: its commits are not pushed."
