import json
import subprocess

from charles.integrations.agent_cli import launcher
from charles.integrations.agent_cli import trust
from charles.integrations.git import worktree
from tests.utils.runs import git
from tests.utils.runs import git_repo


def trusted(config) -> dict[str, bool]:
    return {k: v.get("hasTrustDialogAccepted") for k, v in json.loads(config.read_text())["projects"].items()}


def test_config_follows_claude_config_dir(monkeypatch, tmp_path):
    assert trust.config_path() == tmp_path / "claude-config" / ".claude.json"
    monkeypatch.delenv(trust.CONFIG_DIR_ENV)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert trust.config_path() == tmp_path / "home" / ".claude.json"


def test_a_run_worktree_trusts_its_repository_keeping_the_rest(tmp_path, claude_config):
    repo = git_repo(tmp_path / "repo").resolve()
    wt = repo / ".charles" / "worktrees" / "run-1"
    git(repo, "worktree", "add", "-q", str(wt), "-b", "charles/run-1")
    (wt / "sub").mkdir()
    claude_config.parent.mkdir()
    other = {"hasTrustDialogAccepted": False, "allowedTools": ["Read"]}
    claude_config.write_text(json.dumps({"numStartups": 3, "projects": {"/x": other, str(repo): {"mcpServers": {}}}}))
    trust.trust(str(wt / "sub"))
    saved = json.loads(claude_config.read_text())
    assert saved["numStartups"] == 3
    assert saved["projects"]["/x"] == other
    assert saved["projects"][str(repo)] == {"mcpServers": {}, "hasTrustDialogAccepted": True}
    assert claude_config.stat().st_mode & 0o777 == 0o600
    assert [p.name for p in claude_config.parent.iterdir()] == [".claude.json"]  # no temporary file left


def test_already_trusted_is_left_untouched(tmp_path, claude_config):
    folder = (tmp_path / "plain").resolve()
    folder.mkdir()
    trust.trust(str(folder))  # no config yet: created
    assert trusted(claude_config) == {str(folder): True}
    before = claude_config.stat().st_mtime_ns
    trust.trust(str(folder))
    assert claude_config.stat().st_mtime_ns == before


def test_a_config_it_cannot_read_is_not_touched(tmp_path, claude_config, caplog):
    claude_config.parent.mkdir()
    for broken in ("{not json", "[]", '{"projects": []}', json.dumps({"projects": {str(tmp_path.resolve()): 1}})):
        claude_config.write_text(broken)
        trust.trust(str(tmp_path))
        assert claude_config.read_text() == broken
    assert caplog.text.count("marking") == 4


def test_a_failed_write_leaves_no_temporary_file(tmp_path, claude_config, monkeypatch):
    claude_config.parent.mkdir()
    claude_config.write_text("{}")

    def refuse(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(trust.os, "replace", refuse)
    trust.trust(str(tmp_path))
    assert [p.name for p in claude_config.parent.iterdir()] == [".claude.json"]
    assert claude_config.read_text() == "{}"


def test_a_concurrent_write_that_undoes_it_is_logged(tmp_path, claude_config, monkeypatch, caplog):
    real = trust.os.replace

    def then_claude_writes(src, dst):
        real(src, dst)
        claude_config.write_text("{}")

    monkeypatch.setattr(trust.os, "replace", then_claude_writes)
    trust.trust(str(tmp_path))
    assert "undid it" in caplog.text


def test_git_failing_trusts_nothing(tmp_path, claude_config, monkeypatch):
    monkeypatch.setattr(
        worktree, "_git", lambda *_a, **_k: (_ for _ in ()).throw(subprocess.TimeoutExpired(["git", "rev-parse"], 60))
    )
    assert worktree.repository_root(tmp_path) is None
    trust.trust(str(tmp_path))
    assert not claude_config.exists()


def test_repository_root_outside_a_checkout(tmp_path):
    bare = tmp_path / "b.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    assert worktree.repository_root(bare) == bare  # a bare repository has no checkout
    repo = tmp_path / "r"
    subprocess.run(["git", "init", "-q", f"--separate-git-dir={tmp_path / 'gitdir'}", str(repo)], check=True)
    assert worktree.repository_root(repo).resolve() == repo.resolve()


def test_only_claude_prepares_its_folder(tmp_path, claude_config):
    launcher.prepare_folder("pi", str(tmp_path))
    assert not claude_config.exists()
    launcher.prepare_folder("claude", str(tmp_path))
    assert trusted(claude_config) == {str(tmp_path.resolve()): True}
