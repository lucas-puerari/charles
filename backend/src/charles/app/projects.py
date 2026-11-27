"""Projects: the repositories of the workspace and those the console's sessions worked in, with their sessions.

A project is a checkout: a main one or a git worktree of it. Charles' run worktrees
(``<repo>/.charles/worktrees/run-N``) are not projects: their sessions count for their repository.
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

Kind = Literal["main", "worktree"]


@dataclass(frozen=True)
class Project:
    """A checkout and its sessions.

    ``path``: as the sessions recorded it when they did (what the sessions filter matches), else as found on disk.
    ``kind``: ``None`` when the folder is no git checkout now (moved, deleted, or a folder inside a repository).
    ``main``: a worktree's main checkout, when known.
    ``cost``: in the last ``days`` days, as Analytics' cost per project.
    """

    path: str
    name: str
    kind: Kind | None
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


def _project(path: str, repo: Repo | None, *, in_workspace: bool, activity: RepoActivity | None) -> Project:
    kind: Kind | None = None if repo is None else "worktree" if repo.worktree else "main"
    return Project(
        path=path,
        name=repo.name if repo else Path(path).name or path,
        kind=kind,
        main=repo.main if repo else None,
        remote=repo.remote if repo else None,
        branch=repo.branch if repo else None,
        in_workspace=in_workspace,
        sessions=activity.sessions if activity else 0,
        running=activity.running if activity else 0,
        needs_you=activity.needs_you if activity else 0,
        last_activity=activity.last_activity if activity else None,
        cost=activity.cost if activity else 0.0,
    )


def _order(project: Project) -> tuple[str, bool, str]:
    """Each main checkout followed by its worktrees; a worktree whose main is unknown sorts as its own."""
    return _same(project.main or project.path), project.kind == "worktree", project.path


def list_projects(database: Database, days: int) -> list[Project]:
    """Every repository of the workspace, sessions or not, and every other folder sessions worked in."""
    with database.session() as session:
        folders = workspace_views.get_folders(session)
        activity = session_views.repo_activity(session, days)
    found = {_same(r.path): r for r in find_repos(folders)}
    projects: list[Project] = []
    for act in activity:
        repo = found.pop(_same(act.path), None)
        in_workspace = repo is not None
        repo = repo or read_repo(Path(act.path))
        projects.append(_project(act.path, repo, in_workspace=in_workspace, activity=act))
    projects += [_project(r.path, r, in_workspace=True, activity=None) for r in found.values()]
    return sorted(projects, key=_order)
