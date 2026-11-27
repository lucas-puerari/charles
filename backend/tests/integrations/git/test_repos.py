"""Repository discovery on disk: remotes, worktrees, and broken or unreadable metadata."""

from pathlib import Path

import pytest

from charles.integrations.git import repos
from tests.utils.repos import make_repo
from tests.utils.repos import make_worktree


def test_find_repos_remotes_and_worktrees(tmp_path):
    app = make_repo(tmp_path / "work" / "grp" / "app")
    make_repo(tmp_path / "work" / "https", url="https://github.com/o/r.git/")
    make_repo(tmp_path / "work" / "nourl", url=None)
    make_worktree(app, tmp_path / "work" / "app-review-1")
    (tmp_path / "work" / "node_modules" / "x").mkdir(parents=True)
    make_repo(tmp_path / "work" / "a" / "b" / "c" / "too-deep")
    found = {Path(r.path).name: r for r in repos.find_repos([str(tmp_path / "work")])}
    assert set(found) == {"app", "https", "nourl", "app-review-1"}
    assert found["app"].remote == "grp/sub/app"
    assert found["https"].remote == "o/r"
    assert found["nourl"].remote is None
    assert found["app-review-1"].worktree
    assert found["app-review-1"].remote == "grp/sub/app"
    assert found["app-review-1"].main == str(app.resolve())
    assert found["app"].main is None
    ordered = repos.find_repos([str(tmp_path / "work")])
    assert ordered[-1].worktree  # main clones first


def test_broken_git_metadata(tmp_path):
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / ".git").write_text("gitdir: /nowhere\n")
    assert repos.git_dir(broken) == (Path("/nowhere"), True)
    unreadable = tmp_path / "unreadable"
    (unreadable / ".git").mkdir(parents=True)
    (unreadable / ".git" / "config").write_text("not [ an ini\n[[[")
    assert repos.remote_path(unreadable) is None
    assert repos.main_checkout(broken) is None  # its main checkout is unknown, not "/"
    missing = tmp_path / "missing-dotgit-file"
    missing.mkdir()
    assert repos.git_dir(missing)[1] is True


def test_unreadable_folder_is_skipped(tmp_path, monkeypatch: pytest.MonkeyPatch):
    (tmp_path / "locked").mkdir()
    real_iterdir = Path.iterdir

    def iterdir(self):
        if self.name == "locked":
            raise PermissionError
        return real_iterdir(self)

    monkeypatch.setattr(Path, "iterdir", iterdir)
    assert repos.find_repos([str(tmp_path)]) == []


def test_worktree_with_a_relative_gitdir(tmp_path, monkeypatch):
    """Git worktree.useRelativePaths writes ``gitdir: ../main/.git/worktrees/<name>``: resolved from the worktree."""
    main = make_repo(tmp_path / "main")
    gitdir = main / ".git" / "worktrees" / "wt"
    gitdir.mkdir(parents=True)
    (gitdir / "commondir").write_text("../..\n")
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: ../main/.git/worktrees/wt\n")
    elsewhere = tmp_path / "elsewhere" / "deep"
    elsewhere.mkdir(parents=True)
    monkeypatch.chdir(elsewhere)  # the process runs from anywhere: the path is relative to the worktree
    assert repos.git_dir(worktree) == ((main / ".git").resolve(), True)
    assert repos.remote_path(worktree) == "grp/sub/app"


def test_head_branch_of_clones_and_worktrees(tmp_path):
    """The checked-out branch comes from the checkout's own ``HEAD``: the worktree's, not the main clone's."""
    app = make_repo(tmp_path / "app")
    (app / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    wt = make_worktree(app, tmp_path / "app-feat")
    (app / ".git" / "worktrees" / "app-feat" / "HEAD").write_text("ref: refs/heads/feat/login\n")
    found = {Path(r.path).name: r.branch for r in repos.find_repos([str(tmp_path)])}
    assert found == {"app": "main", "app-feat": "feat/login"}
    assert repos.head_branch(wt) == "feat/login"
    (app / ".git" / "HEAD").write_text("0123456789abcdef0123456789abcdef01234567\n")
    assert repos.head_branch(app) is None  # detached
    (app / ".git" / "HEAD").write_text("ref: refs/remotes/origin/main\n")
    assert repos.head_branch(app) is None
    (app / ".git" / "HEAD").unlink()
    assert repos.head_branch(app) is None
    nothing = tmp_path / "nothing"
    nothing.mkdir()
    assert repos.head_branch(nothing) is None


def test_read_repo_of_one_folder(tmp_path):
    app = make_repo(tmp_path / "app")
    wt = make_worktree(app, tmp_path / "app-feat")
    assert repos.read_repo(tmp_path / "plain") is None
    main = repos.read_repo(app)
    assert main is not None
    assert (main.worktree, main.main) == (False, None)
    linked = repos.read_repo(wt)
    assert linked is not None
    assert (linked.worktree, linked.main) == (True, str(app.resolve()))
