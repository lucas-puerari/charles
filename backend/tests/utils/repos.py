"""Builders for workspace tests: a fake home folder, git repositories and worktrees on disk."""

from pathlib import Path

import pytest

from charles.modules.workspace.domain import folders


def fake_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home folder under ``tmp_path`` (tests run outside the real home), used by every folder check."""
    root = (tmp_path / "user-home").resolve()
    root.mkdir()

    def home() -> Path:
        return root

    monkeypatch.setattr(folders, "home", home)
    return root


def make_repo(path: Path, url: str | None = "git@gitlab.example:grp/sub/app.git") -> Path:
    (path / ".git").mkdir(parents=True)
    lines = ["[core]", "\tbare = false"]
    if url:
        lines += [
            '[remote "origin"]',
            f"\turl = {url}",
            "\tfetch = +refs/heads/*:refs/remotes/origin/*",
            "\tfetch = +refs/tags/*:refs/tags/*",
        ]
    (path / ".git" / "config").write_text("\n".join(lines) + "\n")
    return path


def make_worktree(main: Path, path: Path) -> Path:
    gitdir = main / ".git" / "worktrees" / path.name
    gitdir.mkdir(parents=True)
    (gitdir / "commondir").write_text("../..\n")
    path.mkdir(parents=True)
    (path / ".git").write_text(f"gitdir: {gitdir}\n")
    return path
