import json
import os
import subprocess

import pytest
from sqlalchemy import select

from charles.app.bootstrap import bootstrap
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.service.ingest import claude_registry as reg
from tests.conftest import add_session


def write_entry(claude_dir, pid, sid, **kw):
    sessions = claude_dir / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    data = {"pid": pid, "sessionId": sid, "cwd": "/w/proj", "name": "fix-ci", "status": "busy"}
    data |= {"startedAt": 1794917249133, "statusUpdatedAt": 1794925129696, **kw}
    (sessions / f"{pid}.json").write_text(json.dumps(data))


def rows(database):
    with database.session() as db:
        return {r.external_id: (r.online, r.status, r.pid) for r in db.scalars(select(AgentSession))}


def test_map_status():
    assert reg.map_status("busy") == "running"
    assert reg.map_status("shell") == "running"
    assert reg.map_status("idle") == "idle"
    assert reg.map_status("waiting_for_permission") == "waiting"
    assert reg.map_status(None) == "running"


def test_is_claude_process(monkeypatch):
    assert not reg.is_claude_process(os.getpid())  # alive, but python, not claude
    monkeypatch.setattr(os, "kill", lambda _p, _s: (_ for _ in ()).throw(ProcessLookupError()))
    assert not reg.is_claude_process(1)
    monkeypatch.setattr(os, "kill", lambda _p, _s: (_ for _ in ()).throw(PermissionError()))
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: subprocess.CompletedProcess([], 0, "claude\n", ""))
    assert reg.is_claude_process(1)

    def boom(*_a, **_k):
        raise OSError

    monkeypatch.setattr(subprocess, "run", boom)
    assert not reg.is_claude_process(1)


@pytest.mark.parametrize(
    ("command", "is_claude"),
    [
        ("claude", True),
        ("/opt/homebrew/bin/claude", True),
        ("/Users/me/.local/share/claude/versions/2.0.5", True),
        ("/Users/me/project/.claude/worktrees/agent-1/backend/.venv/bin/python3", False),
        ("/usr/bin/python3", False),
        ("", False),
    ],
)
def test_is_claude_command(command, is_claude):
    assert reg.is_claude_command(command) is is_claude


def test_read_registry_skips_bad_files(tmp_path):
    write_entry(tmp_path, 10, "a")
    (tmp_path / "sessions" / "bad.json").write_text("{nope")
    (tmp_path / "sessions" / "list.json").write_text("[1]")
    (tmp_path / "sessions" / "nopid.json").write_text('{"sessionId": "x"}')
    assert [e["sessionId"] for e in reg.read_registry(tmp_path)] == ["a"]
    assert reg.read_registry(tmp_path / "missing") == []


def test_scan_marks_online_and_offline(database, tmp_path, monkeypatch):
    alive = {10, 11}
    monkeypatch.setattr(reg, "is_claude_process", lambda pid: pid in alive)
    write_entry(tmp_path, 10, "a", status="idle")
    write_entry(tmp_path, 11, "b", statusUpdatedAt=None, updatedAt=None, name=None, cwd=None)
    write_entry(tmp_path, 12, "dead")
    add_session(database, cli="claude", external_id="old", online=True, pid=99)
    assert reg.scan(tmp_path, bootstrap(database)) == 3
    assert rows(database) == {"a": (True, "idle", 10), "b": (True, "running", 11), "old": (False, "idle", None)}
    with database.session() as db:
        a = db.scalar(select(AgentSession).where(AgentSession.external_id == "a"))
        assert (a.project_dir, a.title) == ("/w/proj", "fix-ci")
        assert a.last_event_at is not None
    assert reg.scan(tmp_path, bootstrap(database)) == 0  # nothing changed
    alive.discard(10)
    assert reg.scan(tmp_path, bootstrap(database)) == 1
    assert rows(database)["a"][0] is False


def test_a_session_in_charles_terminal_is_marked_with_it(database, tmp_path, monkeypatch):
    monkeypatch.setattr(reg, "is_claude_process", lambda _pid: True)
    monkeypatch.setattr(reg.tmux, "live_targets", lambda: {10: "charles-claude-1"})
    write_entry(tmp_path, 10, "a")
    write_entry(tmp_path, 11, "b")
    reg.scan(tmp_path, bootstrap(database))
    with database.session() as db:
        terminals = {s.external_id: s.terminal for s in db.scalars(select(AgentSession))}
    assert terminals == {"a": "charles-claude-1", "b": None}
    assert reg.scan(tmp_path, bootstrap(database), {}) == 1  # out of the terminal: not controllable again
