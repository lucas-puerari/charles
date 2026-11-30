"""Claude Code's folder trust, granted by Charles so a run never stops at "Do you trust this folder?".

Claude Code (checked on 2.1.318) keeps trust per folder in its global config (``~/.claude.json``, or
``$CLAUDE_CONFIG_DIR/.claude.json``), as ``projects[<folder>].hasTrustDialogAccepted``. Inside a git repository only
the repository's own folder counts, never a folder above it; a worktree counts as its main checkout. Charles marks that
folder trusted before each claude run, as Claude Code's own message suggests for scripts. Trusting a repository lets
its Claude Code settings (hooks, MCP servers) and git configuration run: Charles only runs your own projects.
"""

import json
import logging
import os
from pathlib import Path
import tempfile
from typing import Any

from charles.integrations.git import worktree

log = logging.getLogger(__name__)

CONFIG_DIR_ENV = "CLAUDE_CONFIG_DIR"
_TRUSTED = "hasTrustDialogAccepted"


def config_path() -> Path:
    """Claude Code's global config file."""
    folder = os.environ.get(CONFIG_DIR_ENV)
    return Path(folder) / ".claude.json" if folder else Path.home() / ".claude.json"


def trust(workdir: str) -> None:
    """Mark the folder Claude Code checks for ``workdir`` (its repository's main checkout) as trusted.

    Never raises: when it cannot, the run starts anyway and fails on the trust screen, saying what to do.
    """
    root = worktree.repository_root(workdir)
    if root is None:
        return
    try:
        _mark(config_path().resolve(), str(root.resolve()))
    except (OSError, ValueError, TypeError) as exc:  # ValueError: not JSON
        log.warning("marking %s trusted for Claude Code failed: %s", root, exc)


def _mark(config: Path, folder: str) -> None:
    """Set ``projects[folder].hasTrustDialogAccepted`` in ``config``, leaving everything else as it is.

    The file is replaced whole (written next to it, then renamed), so a reader never sees half of it. A claude
    session writing it at the same moment may undo the change: it is read back, and a miss is logged.
    """
    data: Any = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    if not isinstance(data, dict):
        raise TypeError(f"{config} is not a JSON object")
    projects = data.setdefault("projects", {})
    entry = projects.setdefault(folder, {}) if isinstance(projects, dict) else None
    if not isinstance(entry, dict):
        raise TypeError(f"{config}: projects is not as Claude Code writes it")
    if entry.get(_TRUSTED) is True:
        return
    entry[_TRUSTED] = True
    config.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=config.parent, prefix=f".{config.name}.", suffix=".charles")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=2)
        os.chmod(temporary, 0o600)  # ruff: ignore[os-chmod] - the config holds account data: owner only
        Path(temporary).replace(config)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    saved = json.loads(config.read_text(encoding="utf-8")).get("projects", {}).get(folder, {})
    if saved.get(_TRUSTED) is not True:
        log.warning("marking %s trusted for Claude Code: another write to %s undid it", folder, config)
    else:
        log.info("marked %s trusted for Claude Code", folder)
