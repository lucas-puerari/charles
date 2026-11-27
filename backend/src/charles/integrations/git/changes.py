"""What a session changed in its folder: the files and their diffs, read with git now and never stored.

A run's worktree (``.charles/worktrees/run-<id>``) is compared with the commit its branch started from, so the run's
commits count too; any other folder (``charles run`` in a repository) with ``HEAD``, so only uncommitted changes.
Untracked files count as added. git runs without external diff drivers or text conversion, which a repository's
config could otherwise point at any command.
"""

from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from pathlib import Path
import re
import subprocess  # ruff: ignore[suspicious-subprocess-import]
from typing import Literal

from charles.integrations.git.worktree import CHARLES_DIR
from charles.integrations.git.worktree import run_branch

# Beyond these, files are listed without their diff (or not at all): the console shows a review, not a whole repo.
MAX_FILES = 200
MAX_FILE_PATCH = 100_000
MAX_PATCH = 1_000_000
MAX_UNTRACKED_BYTES = 200_000
GIT_TIMEOUT = 30

_DIFF = ("--no-ext-diff", "--no-textconv", "--no-color", "--no-renames")
_RUN_DIR = re.compile(r"run-(\d+)")

Status = Literal["added", "modified", "deleted"]
Base = Literal["run", "head"]


class ChangesUnavailableError(Exception):
    """The changes cannot be read: ``reason`` says why, for the console."""

    def __init__(self, reason: str) -> None:
        """Keep the reason the console shows."""
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class FileChange:
    """One changed file: lines added and removed, and its diff from the first hunk on.

    ``patch`` is ``None`` for a binary file or a diff too large to show, empty for an empty file.
    """

    path: str
    status: Status
    added: int
    removed: int
    binary: bool = False
    patch: str | None = None


@dataclass(frozen=True)
class Changes:
    """The changed files of a folder, against ``base`` (``run``: where the run started; ``head``: uncommitted only)."""

    base: Base
    files: list[FileChange] = field(default_factory=list)
    truncated: bool = False


def _git(*args: str, cwd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
        ["git", "-c", "core.quotepath=off", *args],  # ruff: ignore[start-process-with-partial-path]
        cwd=cwd,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=GIT_TIMEOUT,
        check=False,
    )


def _run_start(workdir: Path) -> str | None:
    """The commit a run's branch was created on, from its reflog; ``None`` for a folder that is not a run's worktree."""
    match = _RUN_DIR.fullmatch(workdir.name)
    if not match or workdir.parent.name != "worktrees" or workdir.parent.parent.name != CHARLES_DIR:
        return None
    branch = f"refs/heads/{run_branch(int(match.group(1)))}"
    log = _git("reflog", "show", "--format=%H %gs", branch, "--", cwd=str(workdir))
    oldest = log.stdout.strip().splitlines()[-1:]  # a failed git prints nothing on stdout
    if not oldest or " branch: Created from" not in oldest[0]:
        return None  # the reflog expired, or the branch was not made by Charles
    # The fork point, should the branch have been rebased since.
    return _git("merge-base", oldest[0].split(" ", 1)[0], "HEAD", cwd=str(workdir)).stdout.strip() or None


def _numstat(base: str, cwd: str) -> list[tuple[int | None, int | None, str]]:
    out = _git("diff", *_DIFF, "--numstat", base, "--", cwd=cwd)
    if out.returncode != 0:
        raise ChangesUnavailableError(f"git diff failed: {out.stderr.strip()[:300]}")
    rows: list[tuple[int | None, int | None, str]] = []
    for line in out.stdout.splitlines():
        added, removed, path = line.split("\t", 2)
        rows.append((None if added == "-" else int(added), None if removed == "-" else int(removed), path))
    return rows


def _header_path(header: str) -> str:
    """The path of a ``diff --git a/P b/P`` header: both sides name the same file without renames."""
    sides = header.removeprefix("diff --git ")
    return sides[2 : 2 + (len(sides) - 5) // 2]


def _patches(base: str, cwd: str) -> dict[str, tuple[Status, str]]:
    """Each file's status and diff body by path (a path git quotes is left out: it then shows no diff)."""
    out = _git("diff", *_DIFF, base, "--", cwd=cwd)
    parts = re.split(r"^(diff --git .*)$\n?", out.stdout, flags=re.MULTILINE)[1:]
    result: dict[str, tuple[Status, str]] = {}
    for header, chunk in zip(parts[::2], parts[1::2], strict=True):
        status: Status = "modified"
        if re.search(r"^new file mode", chunk, flags=re.MULTILINE):
            status = "added"
        elif re.search(r"^deleted file mode", chunk, flags=re.MULTILINE):
            status = "deleted"
        hunk = chunk.find("@@")
        result[_header_path(header)] = (status, chunk[hunk:] if hunk >= 0 else "")  # a mode change alone: no hunk
    return result


def _untracked(cwd: str) -> list[FileChange]:
    """Files git does not track and does not ignore, as added: their whole text as the diff (none when too large)."""
    out = _git("ls-files", "--others", "--exclude-standard", "-z", cwd=cwd)
    paths = [p for p in out.stdout.split("\0") if p]
    files: list[FileChange] = []
    for path in paths[: MAX_FILES + 1]:
        target = Path(cwd) / path
        try:
            data = target.read_bytes() if target.stat().st_size <= MAX_UNTRACKED_BYTES else None
        except OSError:
            continue  # gone since git listed it, or unreadable
        if data is None:
            files.append(FileChange(path=path, status="added", added=0, removed=0))
        elif b"\0" in data:
            files.append(FileChange(path=path, status="added", added=0, removed=0, binary=True))
        else:
            lines = data.decode(errors="replace").splitlines()
            head = f"@@ -0,0 +1,{len(lines)} @@\n" if lines else ""
            patch = head + "".join(f"+{line}\n" for line in lines)
            files.append(FileChange(path=path, status="added", added=len(lines), removed=0, patch=patch))
    return files


def _tracked(base: str, cwd: str) -> list[FileChange]:
    stats = _numstat(base, cwd)
    patches = _patches(base, cwd)
    files: list[FileChange] = []
    for added, removed, path in stats[: MAX_FILES + 1]:
        status: Status = "modified"
        patch: str | None = None
        if path in patches:
            status, patch = patches[path]
        binary = added is None
        files.append(FileChange(path, status, added or 0, removed or 0, binary=binary, patch=None if binary else patch))
    return files


def _capped(files: list[FileChange]) -> tuple[list[FileChange], bool]:
    """At most :data:`MAX_FILES` files; a diff larger than its share is dropped (the file stays, with its counts)."""
    kept: list[FileChange] = []
    budget = MAX_PATCH
    for f in sorted(files, key=lambda f: f.path)[:MAX_FILES]:
        size = len(f.patch or "")
        if size > min(MAX_FILE_PATCH, budget):
            kept.append(replace(f, patch=None))
            continue
        budget -= size
        kept.append(f)
    return kept, len(files) > MAX_FILES


def read_changes(workdir: str) -> Changes:
    """The files changed in ``workdir`` and their diffs.

    Raises:
        ChangesUnavailableError: the folder is gone or not in a git repository, or git failed, timed out or is
            not installed.
    """
    folder = Path(workdir)
    if not folder.is_dir():
        raise ChangesUnavailableError("The session's folder is gone: its worktree may have been removed")
    try:
        # Paths from the top of the repository, whichever folder of it the session ran in.
        top = _git("rev-parse", "--show-toplevel", cwd=workdir).stdout.strip()
        if not top:
            raise ChangesUnavailableError("The session's folder is not in a git repository")
        start = _run_start(folder)
        files, truncated = _capped(_tracked(start or "HEAD", top) + _untracked(top))
    except FileNotFoundError as exc:
        raise ChangesUnavailableError("git is not installed: install it (Settings, Workspace, Git)") from exc
    except subprocess.TimeoutExpired as exc:
        raise ChangesUnavailableError(f"git {exc.cmd[3]} timed out") from exc
    return Changes(base="run" if start else "head", files=files, truncated=truncated)
