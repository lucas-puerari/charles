import subprocess

import pytest

from charles.core.exceptions import InvalidOperationError
from charles.integrations.git import worktree
from tests.utils.runs import git
from tests.utils.runs import git_repo


def test_remove_worktree_skips_plain_folders_and_missing_ones(tmp_path):
    assert worktree.remove_worktree(1, str(tmp_path), str(tmp_path)) is None
    assert worktree.remove_worktree(1, str(tmp_path / "gone"), str(tmp_path)) is None


def test_prepare_workdir_outside_git_or_in_a_kept_worktree(tmp_path):
    kept = tmp_path / "kept"
    kept.mkdir()
    assert worktree.prepare_workdir(3, str(tmp_path), str(kept)) == str(kept)  # a resumed session runs there
    assert worktree.prepare_workdir(3, str(tmp_path), str(tmp_path / "gone")) == str(tmp_path)  # not a git project
    assert worktree.run_branch(3) == "charles/run-3"


def _timeout(*args, cwd):
    raise subprocess.TimeoutExpired(["git", *args], 60)


def test_a_git_timeout_is_a_handled_error(tmp_path, monkeypatch):
    monkeypatch.setattr(worktree, "_git", _timeout)
    with pytest.raises(InvalidOperationError, match="git rev-parse timed out"):
        worktree.prepare_workdir(3, str(tmp_path), None)  # never taken for "not a git project"
    workdir = tmp_path / "run-3"
    workdir.mkdir()
    assert (
        worktree.remove_worktree(3, str(workdir), str(tmp_path)) == f"Worktree kept at {workdir}: git status timed out."
    )


def test_a_git_timeout_after_the_removal_keeps_the_branch(tmp_path, monkeypatch):
    workdir = tmp_path / "run-3"
    workdir.mkdir()

    def remove_then_time_out(*args, cwd):
        if args[:2] == ("worktree", "remove"):
            workdir.rmdir()
        elif args[0] == "for-each-ref" and cwd == str(tmp_path):
            _timeout(*args, cwd=cwd)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(worktree, "_git", remove_then_time_out)
    assert (
        worktree.remove_worktree(3, str(workdir), str(tmp_path))
        == "Worktree removed; branch charles/run-3 kept: git for-each-ref timed out."
    )


def test_a_resumed_run_cleans_the_branch_of_the_run_that_made_the_worktree(tmp_path):
    repo = git_repo(tmp_path / "app")
    workdir = repo / ".charles" / "worktrees" / "run-1"
    worktree._git("worktree", "add", str(workdir), "-b", worktree.run_branch(1), cwd=str(repo))
    assert worktree.remove_worktree(9, str(workdir), str(repo)) == "Worktree removed."
    assert worktree._git("branch", "--list", worktree.run_branch(1), cwd=str(repo)).stdout.strip() == ""


def test_git_that_cannot_run_is_a_handled_error(tmp_path, monkeypatch):
    def missing(*args, cwd):
        raise FileNotFoundError(2, "No such file or directory", "git")

    monkeypatch.setattr(worktree, "_git", missing)
    workdir = tmp_path / "run-3"
    workdir.mkdir()
    assert worktree.remove_worktree(3, str(workdir), str(tmp_path)) == (
        f"Worktree kept at {workdir}: git could not run ([Errno 2] No such file or directory: 'git')."
    )


def _missing(*_args, cwd):
    raise FileNotFoundError(2, "No such file or directory", "git")


def test_missing_git_is_a_handled_error(tmp_path, monkeypatch):
    monkeypatch.setattr(worktree, "_git", _missing)
    with pytest.raises(InvalidOperationError, match="git is not installed"):
        worktree.prepare_workdir(3, str(tmp_path), None)  # never taken for "not a git project"


def test_a_project_in_a_subfolder_runs_in_that_subfolder_of_the_worktree(tmp_path):
    repo = git_repo(tmp_path / "app")
    (repo / "frontend").mkdir()
    (repo / "frontend" / "package.json").write_text("{}")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "frontend")
    workdir = worktree.prepare_workdir(4, str(repo / "frontend"), None)
    root = repo / ".charles" / "worktrees" / "run-4"
    assert workdir == str(root / "frontend")  # never the repository above the project
    assert worktree.run_worktree(workdir) == (root, 4)
    assert worktree.remove_worktree(4, workdir, str(repo / "frontend")) == "Worktree removed."
    assert not root.exists()


def test_a_project_at_the_top_runs_at_the_top_of_the_worktree(tmp_path):
    repo = git_repo(tmp_path / "app")
    assert worktree.prepare_workdir(5, str(repo), None) == str(repo / ".charles" / "worktrees" / "run-5")
    assert worktree.run_worktree(repo) is None


def test_a_folder_that_is_no_run_worktree_cleans_the_branch_of_the_run_itself(tmp_path, monkeypatch):
    workdir = tmp_path / "kept"
    workdir.mkdir()
    calls = []

    def ok(*args, cwd):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(worktree, "_git", ok)
    worktree.remove_worktree(8, str(workdir), str(tmp_path))
    assert ("branch", "-D", "charles/run-8") not in calls  # nothing else holds it: the branch stays
    assert ("merge-base", "--is-ancestor", "HEAD", "refs/heads/charles/run-8") in calls
