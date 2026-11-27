"""Agent CLIs in tmux: start one, find it again, type into it, close it.

Everything runs on Charles' own tmux server (``tmux -L charles``), never on the user's default one, so Charles
neither sees nor touches their other tmux sessions. tmux keeps that server's socket in a folder only the user can
open (``$TMUX_TMPDIR/tmux-<uid>``, mode 0700): other users of the machine cannot type into these sessions.

Every call is an argv list, never a shell. Text goes in literally (``send-keys -l``, or a paste buffer for
several lines), so nothing a user writes is read as a tmux key name or command. The CLI is the pane's own
command (no shell in between), so the pane's pid is the CLI's pid: the same pid Claude Code's session registry
and the process scans report, which is how a session is matched to its terminal.

Unix only, like the rest of Charles' process handling (``ps``, ``lsof``).
"""

from collections.abc import Sequence
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys
import tempfile
import time

SOCKET = "charles"
RUN_PREFIX = "charles-run-"
USER_PREFIX = "charles-"
# A detached session has no client to size it: a roomy window so TUIs do not wrap everything.
WIDTH, HEIGHT = 200, 50
TIMEOUT_S = 5
# Someone typed in an attached terminal this recently: Charles does not type over them.
TYPING_GRACE_S = 10
# ``new-session -e`` (the variables a run's CLI gets) needs tmux 3.2.
MIN_VERSION = (3, 2)
# tmux sends a whole command to its server in one message and refuses a longer one ("command too long": about
# 16 KiB in tmux 3.8). A longer argv, such as a long prompt, goes through a file instead (``_spilled``).
MAX_COMMAND_BYTES = 8 * 1024
# Reads the argv from its file, removes the file, then becomes the CLI (``exec``: same pid, so the pane's pid is
# still the CLI's). ``-I``: Python ignores the working folder, so a module in the repository is never imported.
_EXEC_FROM_FILE = (
    "import json, os, sys\n"
    "path = sys.argv[1]\n"
    "with open(path, encoding='utf-8') as f:\n"
    "    argv = json.load(f)\n"
    "os.unlink(path)\n"
    "os.execvp(argv[0], argv)\n"
)


class TerminalError(Exception):
    """tmux is missing, or refused or failed a command; the message says which."""


@dataclass(frozen=True)
class Pane:
    """A pane of Charles' tmux server: its session, the pid of its command, whether that command ended.

    ``pid`` is ``None`` once the command ended: tmux forgets it.
    """

    session: str
    pid: int | None
    dead: bool
    exit_status: int | None


def available() -> bool:
    """Can Charles use tmux: installed (on ``PATH``) and at least ``MIN_VERSION``? Runs are headless otherwise."""
    if shutil.which("tmux") is None:
        return False
    found = version()
    return found is not None and found[1] >= MIN_VERSION


@dataclass(frozen=True)
class Status:
    """tmux on this machine: where, which version, whether Charles can use it, and how many terminals run now."""

    path: str | None
    version: str | None
    supported: bool
    terminals: int


def version() -> tuple[str, tuple[int, int]] | None:
    """``("tmux 3.5a", (3, 5))``, or ``None`` when tmux cannot say (missing, or an output Charles cannot read)."""
    try:
        out = _tmux(["-V"]).strip()
    except TerminalError:
        return None
    match = re.search(r"(\d+)\.(\d+)", out)
    return (out, (int(match.group(1)), int(match.group(2)))) if match else None


def status() -> Status:
    """What Settings shows: tmux installed, its version, at least ``MIN_VERSION``, and the live terminals."""
    path = shutil.which("tmux")
    found = version() if path else None
    return Status(
        path=path,
        version=found[0] if found else None,
        supported=found is not None and found[1] >= MIN_VERSION,
        terminals=len(live_targets()) if path else 0,
    )


def run_session_name(run_id: int) -> str:
    """The tmux session of a Charles run: one name per run, so a restarted Charles finds it again."""
    return f"{RUN_PREFIX}{run_id}"


def run_id_of(name: str | None) -> int | None:
    """The run whose tmux session is ``name`` (``charles-run-<id>``), or ``None`` for any other session."""
    suffix = name.removeprefix(RUN_PREFIX) if name and name.startswith(RUN_PREFIX) else ""
    return int(suffix) if suffix.isdigit() else None


def _tmux(args: Sequence[str], *, stdin: str | None = None) -> str:
    """Run ``tmux -L charles <args>``; its stdout, or ``TerminalError``."""
    try:
        out = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            ["tmux", "-L", SOCKET, *args],  # ruff: ignore[start-process-with-partial-path] - found on PATH, as git
            input=stdin,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
        )
    except FileNotFoundError as exc:
        raise TerminalError("tmux is not installed") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise TerminalError(f"tmux failed: {exc}") from exc
    if out.returncode != 0:
        raise TerminalError(out.stderr.strip() or f"tmux exited with {out.returncode}")
    return out.stdout


def start(
    name: str, argv: Sequence[str], *, cwd: str, env: dict[str, str] | None = None, keep_dead: bool = False
) -> int:
    """Start ``argv`` detached in a new tmux session ``name``, in ``cwd``; returns the pid of its pane.

    ``env``: extra variables for the CLI. ``keep_dead``: the pane stays once the CLI exits, so its exit status
    can be read (``panes``) until the session is closed. An argv longer than ``MAX_COMMAND_BYTES`` reaches the
    pane through a private file, which the pane removes before it becomes the CLI.
    """
    flags = [f"-e{key}={value}" for key, value in (env or {}).items()]
    spill = sum(len(a.encode()) + 1 for a in argv) > MAX_COMMAND_BYTES
    path = _spill(argv) if spill else None
    command = [sys.executable, "-I", "-c", _EXEC_FROM_FILE, path] if path else list(argv)
    args = [
        "new-session", "-d", "-P", "-F", "#{pane_pid}", "-s", name, "-c", cwd,
        "-x", str(WIDTH), "-y", str(HEIGHT), *flags, "--", *command,
    ]  # fmt: skip
    if keep_dead:
        args += [";", "set-option", "-w", "-t", name, "remain-on-exit", "on"]
    try:
        out = _tmux(args).strip().splitlines()
    except TerminalError:
        if path:  # nothing started to read it
            Path(path).unlink()
        raise
    if not out or not out[0].isdigit():
        raise TerminalError(f"tmux did not say which process it started: {out!r}")
    return int(out[0])


def _spill(argv: Sequence[str]) -> str:
    """Write ``argv`` to a new file only this user can read (``mkstemp``: mode 0600); its path."""
    fd, path = tempfile.mkstemp(prefix="charles-argv-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(list(argv), f)
    return path


def panes() -> list[Pane]:
    """Every pane of Charles' tmux server; none when tmux is missing or its server is not running."""
    try:
        out = _tmux(["list-panes", "-a", "-F", "#{session_name}\t#{pane_pid}\t#{pane_dead}\t#{pane_dead_status}"])
    except TerminalError:
        return []
    found = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) != 4:  # ruff: ignore[magic-value-comparison]
            continue
        session, pid, dead, status = parts
        if not pid.isdigit() and dead != "1":  # a dead pane has no pid anymore; a live one always has one
            continue
        found.append(
            Pane(
                session=session,
                pid=int(pid) if pid.isdigit() else None,
                dead=dead == "1",
                exit_status=int(status) if status.lstrip("-").isdigit() else None,
            )
        )
    return found


def pane(name: str) -> Pane | None:
    """The pane of session ``name``, or ``None`` once the session is gone."""
    return next((p for p in panes() if p.session == name), None)


def live_targets() -> dict[int, str]:
    """``{pid: session}`` of the panes whose command still runs: the sessions Charles can type into."""
    return {p.pid: p.session for p in panes() if not p.dead and p.pid is not None}


def last_typed(name: str) -> float | None:
    """When someone last typed in a terminal attached to ``name`` (epoch seconds), or ``None`` if none is."""
    try:
        out = _tmux(["list-clients", "-t", name, "-F", "#{client_activity}"])
    except TerminalError:
        return None
    times = [int(v) for v in out.split() if v.isdigit()]
    return max(times) if times else None


def someone_typing(name: str, *, now: float | None = None) -> bool:
    """Did someone type in an attached terminal of ``name`` in the last ``TYPING_GRACE_S`` seconds?"""
    typed = last_typed(name)
    return typed is not None and (now if now is not None else time.time()) - typed < TYPING_GRACE_S


def send_text(name: str, text: str, *, submit: bool = True) -> None:
    """Type ``text`` into session ``name`` literally, then Enter when ``submit``.

    One line goes as keys; several lines as one bracketed paste, so a newline does not submit half of it.
    """
    if "\n" in text:
        buffer = f"{name}-input"
        _tmux(["load-buffer", "-b", buffer, "-"], stdin=text)
        _tmux(["paste-buffer", "-p", "-d", "-b", buffer, "-t", name])
    elif text:
        _tmux(["send-keys", "-t", name, "-l", "--", text])
    if submit:
        _tmux(["send-keys", "-t", name, "Enter"])


def send_keys(name: str, keys: Sequence[str]) -> None:
    """Press ``keys`` (tmux key names, such as ``Down`` or ``Enter``) in session ``name``."""
    if keys:
        _tmux(["send-keys", "-t", name, *keys])


def screen(name: str) -> str:
    """What session ``name`` shows now (its visible lines, blank ones at the end dropped)."""
    return _tmux(["capture-pane", "-p", "-t", name]).rstrip()


def close(name: str) -> bool:
    """End session ``name`` (its CLI gets a hangup). False when it was already gone."""
    try:
        _tmux(["kill-session", "-t", name])
    except TerminalError:
        return False
    return True


def attach_argv(name: str) -> list[str]:
    """The command that shows session ``name`` in the current terminal."""
    return ["tmux", "-L", SOCKET, "attach-session", "-t", name]
