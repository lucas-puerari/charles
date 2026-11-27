import subprocess

import pytest

from charles.integrations.git import changes
from charles.integrations.git.changes import ChangesUnavailableError
from charles.integrations.git.changes import FileChange
from charles.integrations.git.changes import read_changes
from tests.utils.runs import git
from tests.utils.runs import git_repo


def _commit(repo, name, text, message="edit"):
    (repo / name).write_text(text)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message)


def _by_path(found):
    return {f.path: f for f in found.files}


def test_a_folder_outside_git_or_gone_cannot_be_read(tmp_path):
    with pytest.raises(ChangesUnavailableError, match="gone"):
        read_changes(str(tmp_path / "gone"))
    with pytest.raises(ChangesUnavailableError, match="not in a git repository"):
        read_changes(str(tmp_path))


def test_a_plain_repository_shows_its_uncommitted_changes_from_its_top(tmp_path):
    repo = git_repo(tmp_path / "app")
    _commit(repo, "a.txt", "one\ntwo\n")
    _commit(repo, "gone.txt", "bye\n")
    (repo / "a.txt").write_text("one\nTWO\n")
    (repo / "gone.txt").unlink()
    (repo / "new.txt").write_text("hello\nworld\n")
    (repo / "empty.txt").write_text("")
    (repo / "blob.bin").write_bytes(b"\x00\x01")
    (repo / "sub").mkdir()
    found = read_changes(str(repo / "sub"))
    assert found.base == "head"
    assert not found.truncated
    files = _by_path(found)
    assert list(files) == ["a.txt", "blob.bin", "empty.txt", "gone.txt", "new.txt"]
    assert files["a.txt"].status == "modified"
    assert (files["a.txt"].added, files["a.txt"].removed) == (1, 1)
    assert files["a.txt"].patch.startswith("@@ -1,2 +1,2 @@\n one\n-two\n+TWO\n")
    assert files["gone.txt"] == FileChange("gone.txt", "deleted", 0, 1, patch="@@ -1 +0,0 @@\n-bye\n")
    assert files["new.txt"] == FileChange("new.txt", "added", 2, 0, patch="@@ -0,0 +1,2 @@\n+hello\n+world\n")
    assert files["empty.txt"] == FileChange("empty.txt", "added", 0, 0, patch="")
    assert files["blob.bin"] == FileChange("blob.bin", "added", 0, 0, binary=True)


def test_a_run_worktree_counts_its_commits_since_the_run_started(tmp_path):
    repo = git_repo(tmp_path / "app")
    _commit(repo, "a.txt", "one\n")
    workdir = repo / ".charles" / "worktrees" / "run-4"
    git(repo, "worktree", "add", "-q", str(workdir), "-b", "charles/run-4")
    _commit(workdir, "b.txt", "run\n", "run work")
    _commit(workdir, "c.bin", "\x00", "binary")
    (workdir / "a.txt").write_text("one\nmore\n")
    found = read_changes(str(workdir))
    assert found.base == "run"
    files = _by_path(found)
    assert list(files) == ["a.txt", "b.txt", "c.bin"]
    assert files["b.txt"].status == "added"
    assert files["c.bin"] == FileChange("c.bin", "added", 0, 0, binary=True)


def test_a_mode_change_alone_has_no_line_changes(tmp_path):
    repo = git_repo(tmp_path / "app")
    _commit(repo, "run.sh", "echo hi\n")
    (repo / "run.sh").chmod(0o755)
    assert read_changes(str(repo)).files == [FileChange("run.sh", "modified", 0, 0, patch="")]


def test_a_run_folder_without_a_charles_branch_compares_with_head(tmp_path):
    repo = git_repo(tmp_path / "app")
    workdir = repo / ".charles" / "worktrees" / "run-9"
    git(repo, "worktree", "add", "-q", "--detach", str(workdir))
    assert read_changes(str(workdir)).base == "head"  # no charles/run-9 branch: no reflog
    git(repo, "branch", "charles/run-9")
    assert read_changes(str(workdir)).base == "run"
    elsewhere = git_repo(tmp_path / "run-3")
    assert read_changes(str(elsewhere)).base == "head"  # named like a run, not in .charles/worktrees


def test_a_reflog_not_made_by_charles_compares_with_head(tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "app")
    workdir = repo / ".charles" / "worktrees" / "run-2"
    git(repo, "worktree", "add", "-q", str(workdir), "-b", "charles/run-2")
    real = changes._git

    def renamed(*args, cwd):
        out = real(*args, cwd=cwd)
        if args[0] == "reflog":
            return subprocess.CompletedProcess(
                args, 0, out.stdout.replace("branch: Created from", "branch: renamed"), ""
            )
        return out

    monkeypatch.setattr(changes, "_git", renamed)
    assert read_changes(str(workdir)).base == "head"


def test_large_diffs_and_long_lists_are_cut(tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "app")
    _commit(repo, "a.txt", "a\n")
    (repo / "a.txt").write_text("a\n" + "x" * 50 + "\n")
    (repo / "b.txt").write_text("small\n")
    (repo / "c.txt").write_text("y" * 30)
    monkeypatch.setattr(changes, "MAX_FILE_PATCH", 40)
    monkeypatch.setattr(changes, "MAX_UNTRACKED_BYTES", 20)
    found = read_changes(str(repo))
    files = _by_path(found)
    assert files["a.txt"].patch is None  # over its share
    assert (files["a.txt"].added, files["a.txt"].removed) == (1, 0)
    assert files["b.txt"].patch == "@@ -0,0 +1,1 @@\n+small\n"
    assert files["c.txt"] == FileChange("c.txt", "added", 0, 0)  # too large to read
    monkeypatch.setattr(changes, "MAX_FILES", 2)
    found = read_changes(str(repo))
    assert found.truncated
    assert [f.path for f in found.files] == ["a.txt", "b.txt"]


def test_the_total_budget_drops_later_diffs(tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "app")
    (repo / "a.txt").write_text("1234\n")
    (repo / "b.txt").write_text("5678\n")
    monkeypatch.setattr(changes, "MAX_PATCH", 30)
    files = _by_path(read_changes(str(repo)))
    assert files["a.txt"].patch is not None
    assert files["b.txt"].patch is None


def test_git_failures_are_reasons(tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    empty.mkdir()
    git(empty, "init", "-q")
    with pytest.raises(ChangesUnavailableError, match="git diff failed"):
        read_changes(str(empty))  # no commit to compare with

    def timeout(*args, cwd):
        raise subprocess.TimeoutExpired(["git", "-c", "core.quotepath=off", *args], 30)

    monkeypatch.setattr(changes, "_git", timeout)
    with pytest.raises(ChangesUnavailableError, match="git rev-parse timed out"):
        read_changes(str(tmp_path))

    def missing(*args, cwd):
        raise FileNotFoundError("git")

    monkeypatch.setattr(changes, "_git", missing)
    with pytest.raises(ChangesUnavailableError, match="git is not installed"):
        read_changes(str(tmp_path))


def test_a_file_gone_since_listed_is_skipped_and_a_missing_diff_is_none(tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "app")
    _commit(repo, "a.txt", "a\n")
    (repo / "a.txt").write_text("b\n")
    (repo / "new.txt").write_text("n\n")
    real = changes._git

    def vanished(*args, cwd):
        out = real(*args, cwd=cwd)
        if args[0] == "ls-files":
            (repo / "new.txt").unlink()
        if args[0] == "diff" and "--numstat" not in args:
            return subprocess.CompletedProcess(args, 1, "", "")
        return out

    monkeypatch.setattr(changes, "_git", vanished)
    assert read_changes(str(repo)).files == [FileChange("a.txt", "modified", 1, 1)]


def test_each_diff_belongs_to_its_file_by_path(tmp_path):
    repo = git_repo(tmp_path / "app")
    (repo / "dir with b").mkdir()
    _commit(repo, "dir with b/x.txt", "old\n")
    _commit(repo, "z.txt", "z\n")
    (repo / "dir with b" / "x.txt").write_text("new\n")
    (repo / "z.txt").write_text("zz\n")
    files = _by_path(read_changes(str(repo)))
    assert files["dir with b/x.txt"].patch == "@@ -1 +1 @@\n-old\n+new\n"
    assert files["z.txt"].patch == "@@ -1 +1 @@\n-z\n+zz\n"
