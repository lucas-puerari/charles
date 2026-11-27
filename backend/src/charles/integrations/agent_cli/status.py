"""Local readiness of the agent CLIs Charles can launch; never return or read credential values."""

from collections.abc import Iterable
import json
import os
from pathlib import Path
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]

from charles.integrations.agent_cli.launcher import RUN_TEMPLATES

# Credentials may also be supplied through the environment rather than each CLI's auth store.
EMPTY_AUTH_BYTES = len("{}")
KEYS = {
    "claude": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
    "pi": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "opencode": ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "codex": ("OPENAI_API_KEY", "CODEX_API_KEY"),
}


def configured(name: str, executable: str) -> bool:
    """Detect local credentials without launching an agent or making a provider request."""
    if any(os.environ.get(key) for key in KEYS.get(name, ())):
        return True
    home = Path.home()
    if name == "claude":
        try:
            result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
                [executable, "auth", "status", "--json"],
                input="",
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return result.returncode == 0 and json.loads(result.stdout).get("loggedIn") is True
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return False
    if name == "pi":
        store = home / ".pi/agent/auth.json"
    elif name == "opencode":
        store = Path(os.environ.get("XDG_DATA_HOME", str(home / ".local/share"))) / "opencode/auth.json"
    elif name == "codex":
        store = Path(os.environ.get("CODEX_HOME") or home / ".codex") / "auth.json"
    else:
        return False
    try:
        return store.stat().st_size > EMPTY_AUTH_BYTES  # Don't read or expose credentials.
    except OSError:
        return False


def statuses(names: Iterable[str] | None = None) -> list[dict[str, str | bool | None]]:
    """Supported CLIs (``names`` of them, all by default), including those not installed, with a local check."""
    wanted = set(RUN_TEMPLATES if names is None else names)
    result: list[dict[str, str | bool | None]] = []
    for name in (n for n in RUN_TEMPLATES if n in wanted):
        path = shutil.which(name)
        result.append(
            {
                "cli": name,
                "installed": path is not None,
                "configured": bool(path and configured(name, path)),
                "path": path,
            }
        )
    return result
