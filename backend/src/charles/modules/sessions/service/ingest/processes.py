"""Which agent CLI processes are running, and where: online state for CLIs that keep no registry (pi, opencode).

A session is online while a process of its CLI runs in the session's working directory. Charles only
reads the process table (``ps``) and each process's working directory (``lsof``); it never signals them.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
import subprocess  # ruff: ignore[suspicious-subprocess-import]

from charles.core.messagebus import MessageBus
from charles.integrations.tmux import client as tmux
from charles.modules.sessions.domain.commands import MarkLive
from charles.modules.sessions.domain.model import LiveSession


@dataclass(frozen=True)
class Live:
    """A session with a running process; ``status`` from its own history when known."""

    pid: int
    status: str | None = None


def run(argv: list[str]) -> str:
    """Stdout of a short read-only command, or "" when it cannot run."""
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=3, check=False)  # ruff: ignore[subprocess-without-shell-equals-true]
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout


def running(name: str) -> dict[int, str]:
    """``{pid: cwd}`` of every running process whose executable is called ``name`` (macOS and Linux)."""
    pids = []
    for line in run(["/bin/ps", "-axo", "pid=,comm="]).splitlines():
        raw_pid, _, comm = line.strip().partition(" ")
        if raw_pid.isdigit() and Path(comm.strip()).name == name:
            pids.append(int(raw_pid))
    found: dict[int, str] = {}
    for pid in pids:
        lines = run(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"]).splitlines()
        cwd = next((ln[1:] for ln in lines if ln.startswith("n")), None)
        if cwd:
            found[pid] = cwd
    return found


def by_cwd(processes: dict[int, str]) -> dict[str, list[int]]:
    """Processes grouped by working directory, newest pid first (pairs with the newest session)."""
    groups: dict[str, list[int]] = {}
    for pid, cwd in processes.items():
        groups.setdefault(cwd, []).append(pid)
    return {cwd: sorted(pids, reverse=True) for cwd, pids in groups.items()}


def mark_live(bus: MessageBus, cli: str, live: dict[str, Live], terminals: Mapping[int, str] | None = None) -> int:
    """Mark ``live`` sessions of ``cli`` online (with pid and status), every other one offline. Returns changes.

    ``terminals``: ``{pid: tmux session}`` of Charles' terminals (read now when not given): a session whose process
    runs in one is one Charles can type into.
    """
    targets = tmux.live_targets() if terminals is None else terminals
    sessions = tuple(
        LiveSession(
            external_id=sid,
            pid=entry.pid,
            status=entry.status,
            terminal=targets.get(entry.pid),
            run_id=tmux.run_id_of(targets.get(entry.pid)),
        )
        for sid, entry in live.items()
    )
    changed: int = bus.handle(MarkLive(cli=cli, live=sessions))
    return changed
