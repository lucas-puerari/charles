"""Live Claude Code sessions, read from the registry Claude Code itself keeps.

Every running ``claude`` process writes ``~/.claude/sessions/<pid>.json`` with its
session id, working directory, name and a status (``busy``, ``idle``, ``shell``, ...).
Reading it gives online state and "is it waiting for me" without installing anything.
"""

from collections.abc import Mapping
from datetime import UTC
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import subprocess  # ruff: ignore[suspicious-subprocess-import]
from typing import Any

from charles.core.messagebus import MessageBus
from charles.integrations.tmux import client as tmux
from charles.modules.sessions.domain.commands import MarkLive
from charles.modules.sessions.domain.model import LiveSession

log = logging.getLogger(__name__)

CLI = "claude"
_STATUS = {"busy": "running", "shell": "running", "idle": "idle"}
_WAITING_WORDS = ("wait", "permission", "input", "approval", "ask")


def map_status(raw: object) -> str:
    """Claude Code registry status to Charles status (unknown values count as working)."""
    value = str(raw or "").lower()
    if value in _STATUS:
        return _STATUS[value]
    return "waiting" if any(w in value for w in _WAITING_WORDS) else "running"


def is_claude_process(pid: int) -> bool:
    """The PID is alive and still a claude process (guards against PID reuse after a crash)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    try:
        out = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            ["/bin/ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True, timeout=2, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return is_claude_command(out.stdout.strip())


def is_claude_command(command: str) -> bool:
    """``ps -o comm=`` names claude: its executable (``claude``, ``claude-code``) or its install folder.

    The native install runs ``~/.local/share/claude/versions/<version>``, whose file name is a version number.
    Matching the whole path would also take any program under a ``.claude`` folder (agent worktrees) for claude.
    """
    path = Path(command.lower())
    return "claude" in path.name or "claude" in path.parent.parts


def read_registry(claude_dir: Path) -> list[dict[str, Any]]:
    """Entries of ``sessions/*.json`` that parse and carry a pid and a session id."""
    entries = []
    for path in sorted((claude_dir / "sessions").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("pid"), int) and isinstance(data.get("sessionId"), str):
            entries.append(data)
    return entries


def _ms(value: object) -> datetime | None:
    return datetime.fromtimestamp(value / 1000, tz=UTC) if isinstance(value, int | float) else None


def scan(claude_dir: Path, bus: MessageBus, terminals: Mapping[int, str] | None = None) -> int:
    """Mark live sessions online with their status; everything else offline. Returns changed rows.

    ``terminals``: ``{pid: tmux session}`` of Charles' terminals (read now when not given).
    """
    live = {e["sessionId"]: e for e in read_registry(claude_dir) if is_claude_process(e["pid"])}
    targets = tmux.live_targets() if terminals is None else terminals
    changed: int = bus.handle(MarkLive(cli=CLI, live=tuple(_live(sid, entry, targets) for sid, entry in live.items())))
    return changed


def _live(sid: str, entry: dict[str, Any], terminals: Mapping[int, str]) -> LiveSession:
    """What a registry entry says about its session."""
    cwd, name = entry.get("cwd"), entry.get("name")
    return LiveSession(
        external_id=sid,
        pid=entry["pid"],
        status=map_status(entry.get("status")),
        status_at=_ms(entry.get("statusUpdatedAt")) or _ms(entry.get("updatedAt")),
        project_dir=cwd if isinstance(cwd, str) else None,
        title=name if isinstance(name, str) else None,
        started_at=_ms(entry.get("startedAt")),
        terminal=terminals.get(entry["pid"]),
        run_id=tmux.run_id_of(terminals.get(entry["pid"])),
    )
