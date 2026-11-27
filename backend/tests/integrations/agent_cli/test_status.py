"""Agent CLI availability is checked locally, without exposing credentials."""

import json
import subprocess

from charles.integrations.agent_cli import status as agent_cli_status


def test_cli_status_endpoint(client, monkeypatch, tmp_path):
    monkeypatch.setattr(agent_cli_status.Path, "home", lambda: tmp_path)
    for keys in agent_cli_status.KEYS.values():
        for key in keys:
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(agent_cli_status.shutil, "which", lambda name: f"/bin/{name}" if name != "opencode" else None)
    monkeypatch.setattr(
        agent_cli_status.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, '{"loggedIn": true}', ""),
    )
    statuses = {s["cli"]: s for s in client.get("/api/runs/cli-status").json()}
    assert statuses == {
        "claude": {"cli": "claude", "enabled": True, "installed": True, "configured": True, "path": "/bin/claude"},
        "pi": {"cli": "pi", "enabled": True, "installed": True, "configured": False, "path": "/bin/pi"},
        "opencode": {"cli": "opencode", "enabled": True, "installed": False, "configured": False, "path": None},
        "codex": {"cli": "codex", "enabled": True, "installed": True, "configured": False, "path": "/bin/codex"},
    }
    (tmp_path / ".pi/agent").mkdir(parents=True)
    (tmp_path / ".pi/agent/auth.json").write_text(json.dumps({"anthropic": {}}))
    assert {s["cli"]: s for s in client.get("/api/runs/cli-status").json()}["pi"]["configured"]


def test_cli_credentials_are_cli_specific(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_cli_status.Path, "home", lambda: tmp_path)
    for keys in agent_cli_status.KEYS.values():
        for key in keys:
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    monkeypatch.setattr(
        agent_cli_status.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, '{"loggedIn": false}', ""),
    )
    assert not agent_cli_status.configured("claude", "/bin/claude")
    assert agent_cli_status.configured("pi", "/bin/pi")
    assert agent_cli_status.configured("opencode", "/bin/opencode")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    assert agent_cli_status.configured("claude", "/bin/claude")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.delenv("OPENAI_API_KEY")
    store = tmp_path / ".local/share/opencode/auth.json"
    store.parent.mkdir(parents=True)
    store.write_text("{}")
    assert not agent_cli_status.configured("opencode", "/bin/opencode")
    store.write_text('{"anthropic": {"type": "api"}}')
    assert agent_cli_status.configured("opencode", "/bin/opencode")


def test_unknown_cli_and_a_failing_status_check_are_not_configured(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_cli_status.Path, "home", lambda: tmp_path)
    for keys in agent_cli_status.KEYS.values():
        for key in keys:
            monkeypatch.delenv(key, raising=False)

    def broken(*a, **kw):
        raise subprocess.TimeoutExpired(a[0], 5)

    monkeypatch.setattr(agent_cli_status.subprocess, "run", broken)
    assert not agent_cli_status.configured("claude", "/bin/claude")
    assert not agent_cli_status.configured("other", "/bin/other")


def test_codex_login_is_its_auth_store_under_its_home(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_cli_status.Path, "home", lambda: tmp_path)
    for key in (*agent_cli_status.KEYS["codex"], "CODEX_HOME"):
        monkeypatch.delenv(key, raising=False)
    assert not agent_cli_status.configured("codex", "/bin/codex")
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".codex/auth.json").write_text('{"auth_mode": "chatgpt"}')
    assert agent_cli_status.configured("codex", "/bin/codex")
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "elsewhere"))
    assert not agent_cli_status.configured("codex", "/bin/codex")
    monkeypatch.setenv("CODEX_API_KEY", "secret")
    assert agent_cli_status.configured("codex", "/bin/codex")
