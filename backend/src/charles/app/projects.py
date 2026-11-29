"""Projects: the repositories of the workspace and those the console's sessions worked in, with their sessions.

A project is a checkout: a main one or a git worktree of it. A workspace folder is one too when sessions ran in it
(an agent's runs work across its repositories there). Charles' run worktrees (``<repo>/.charles/worktrees/run-N``)
are not projects: their sessions count for their repository.
"""

from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
from typing import Literal

from charles.database.engine import Database
from charles.integrations.git.repos import Repo
from charles.integrations.git.repos import find_repos
from charles.integrations.git.repos import read_repo
from charles.modules.sessions import views as session_views
from charles.modules.sessions.views import RepoActivity
from charles.modules.workspace import views as workspace_views

Kind = Literal["main", "worktree", "workspace", "folder", "missing"]


@dataclass(frozen=True)
class Project:
    """A checkout and its sessions.

    ``path``: as the sessions recorded it when they did (what the sessions filter matches), else as found on disk.
    ``kind``: a repository's ``main`` checkout or a ``worktree`` of it; a ``workspace`` folder itself; else a
    ``folder`` that is no git checkout, or ``missing`` once it is gone (an old run's worktree, a moved repository).
    ``in_workspace``: the folder lies in a workspace folder (or is one).
    ``main``: a worktree's main checkout, when known.
    ``cost``: in the last ``days`` days, as Analytics' cost per project.
    """

    path: str
    name: str
    kind: Kind
    main: str | None
    remote: str | None
    branch: str | None
    in_workspace: bool
    sessions: int
    running: int
    needs_you: int
    last_activity: datetime | None
    cost: float


def _same(path: str) -> str:
    """The key two spellings of one folder share (a symlink, a trailing slash)."""
    return os.path.realpath(path)


def _inside(path: str, folders: list[str]) -> bool:
    real = Path(_same(path))
    return any(real.is_relative_to(_same(f)) for f in folders)


def _kind(path: str, repo: Repo | None, folders: list[str]) -> Kind:
    if repo is not None:
        return "worktree" if repo.worktree else "main"
    if any(_same(path) == _same(f) for f in folders):
        return "workspace"
    return "folder" if Path(path).is_dir() else "missing"


def _project(path: str, repo: Repo | None, *, folders: list[str], activity: RepoActivity | None) -> Project:
    kind = _kind(path, repo, folders)
    return Project(
        path=path,
        name=repo.name if repo else Path(path).name or path,
        kind=kind,
        main=repo.main if repo else None,
        remote=repo.remote if repo else None,
        branch=repo.branch if repo else None,
        in_workspace=_inside(path, folders),
        sessions=activity.sessions if activity else 0,
        running=activity.running if activity else 0,
        needs_you=activity.needs_you if activity else 0,
        last_activity=activity.last_activity if activity else None,
        cost=activity.cost if activity else 0.0,
    )


def _group(project: Project) -> str:
    """A main checkout and its worktrees share a group; a worktree whose main is unknown is its own."""
    return _same(project.main or project.path)


def _ordered(projects: list[Project]) -> list[Project]:
    """The most recently active groups first, then by path; in a group, the main checkout, then its worktrees."""
    latest: dict[str, float] = {}
    for p in projects:
        stamp = p.last_activity.timestamp() if p.last_activity else float("-inf")
        latest[_group(p)] = max(latest.get(_group(p), float("-inf")), stamp)
    return sorted(projects, key=lambda p: (-latest[_group(p)], _group(p), p.kind == "worktree", p.path))


def main_project_of(path: str) -> str | None:
    """The main checkout whose cost ``path`` counts for, as Analytics' cost per project.

    A main checkout is its own; a worktree counts for its main checkout. Anything else (a folder that is no
    checkout, a workspace folder, a worktree whose main is unknown, a folder gone) counts for none: ``None``.
    """
    repo = read_repo(Path(path))
    if repo is None:
        return None
    if not repo.worktree:
        return _same(path)
    return _same(repo.main) if repo.main else None


def list_projects(database: Database, days: int) -> list[Project]:
    """Every repository of the workspace, sessions or not, and every other folder sessions worked in."""
    with database.session() as session:
        folders = workspace_views.get_folders(session)
        activity = session_views.repo_activity(session, days)
    found = {_same(r.path): r for r in find_repos(folders)}
    projects: list[Project] = []
    for act in activity:
        repo = found.pop(_same(act.path), None) or read_repo(Path(act.path))
        projects.append(_project(act.path, repo, folders=folders, activity=act))
    projects += [_project(r.path, r, folders=folders, activity=None) for r in found.values()]
    return _ordered(projects)
