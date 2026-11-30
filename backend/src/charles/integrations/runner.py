"""Running provider CLIs (gh, glab, ntn): Charles reuses their login, it never holds tokens."""

import json
import shutil
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import]
from typing import Any

from charles.integrations import ratelimit
from charles.integrations.base import ProviderError

TIMEOUT = 60


def which(cli: str) -> str | None:
    """Absolute path of ``cli`` if installed."""
    return shutil.which(cli)


def run(argv: list[str], *, stdin: str | None = None, timeout: int = TIMEOUT) -> str:
    """Run a CLI and return stdout; any failure becomes a :class:`ProviderError`."""
    ratelimit.check()
    try:
        # Always give the CLI a closed stdin: some (ntn) wait for a body when stdin is an open pipe.
        proc = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            argv, input=stdin or "", capture_output=True, text=True, timeout=timeout, check=False
        )
    except FileNotFoundError as exc:
        raise ProviderError(f"{argv[0]} is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise ProviderError(f"{argv[0]} timed out after {timeout}s") from exc
    if proc.returncode < 0:  # killed by a signal, e.g. Ctrl+C on `charles serve` reaches its children too
        name = signal.Signals(-proc.returncode).name
        raise ProviderError(f"{argv[0]} was interrupted ({name})", "PROVIDER_INTERRUPTED")
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout).strip().splitlines()
        detail = message[-1] if message else f"exit code {proc.returncode}"
        code = (
            "PROVIDER_AUTH" if any(w in detail.lower() for w in ("401", "auth", "login", "token")) else "PROVIDER_ERROR"
        )
        raise ProviderError(f"{argv[0]}: {detail[:300]}", code)
    return proc.stdout


def run_all(argv: list[str], *, timeout: int = TIMEOUT) -> str:
    """Run a CLI and return stdout and stderr together, whatever the exit code."""
    ratelimit.check()
    try:
        proc = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            argv, input="", capture_output=True, text=True, timeout=timeout, check=False
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise ProviderError(f"{argv[0]} could not run: {exc}") from exc
    return proc.stdout + proc.stderr


def run_json(argv: list[str], *, stdin: str | None = None) -> Any:  # ruff: ignore[any-type]
    """Run a CLI that prints JSON."""
    out = run(argv, stdin=stdin)
    try:
        return json.loads(out)
    except ValueError as exc:
        raise ProviderError(f"{argv[0]} returned invalid JSON") from exc


def version(cli: str) -> str | None:
    """First line of ``cli --version``, if it runs."""
    try:
        out = run([cli, "--version"], timeout=10)
    except ProviderError:
        return None
    lines = out.strip().splitlines()
    return lines[0][:100] if lines else None
