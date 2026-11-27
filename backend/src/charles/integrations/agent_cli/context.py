"""How many tokens a model's context holds, from the model catalogs agent CLIs keep on this machine.

opencode caches models.dev (``{provider: {models: {id: {limit: {context}}}}}``), pi keeps its own store
(``{provider: {models: [{id, contextWindow}]}}``), codex caches OpenAI's (``{models: [{slug, context_window}]}``).
None is fetched: a model in neither has no known window, and
the console then shows its tokens alone. A bare id (Claude Code records ``claude-opus-5-5``) prefers Anthropic's
entry, since other providers may resell the same model with a smaller window.
"""

from functools import lru_cache
import json
import logging
from pathlib import Path
import re
from typing import Any

log = logging.getLogger(__name__)

# Claude Code's alias for the 1M-token context of a model (``opus[1m]``, ``claude-opus-5-5[1m]``).
_ONE_MILLION = re.compile(r"\[1m\]$", re.IGNORECASE)
ONE_MILLION = 1_000_000
_PREFERRED = "anthropic"


def _positive(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _opencode_entries(data: dict[str, Any]) -> list[tuple[str, str, int]]:
    entries: list[tuple[str, str, int]] = []
    for provider, info in data.items():
        models = info.get("models") if isinstance(info, dict) else None
        for model_id, model in (models or {}).items() if isinstance(models, dict) else ():
            limit = model.get("limit") if isinstance(model, dict) else None
            window = _positive(limit.get("context")) if isinstance(limit, dict) else None
            if window:
                entries.append((provider, model_id, window))
    return entries


def _codex_entries(data: dict[str, Any]) -> list[tuple[str, str, int]]:
    models = data.get("models")
    entries: list[tuple[str, str, int]] = []
    for model in models if isinstance(models, list) else ():
        window = _positive(model.get("context_window")) if isinstance(model, dict) else None
        if window and isinstance(model.get("slug"), str):
            entries.append(("openai", model["slug"], window))
    return entries


def _pi_entries(data: dict[str, Any]) -> list[tuple[str, str, int]]:
    entries: list[tuple[str, str, int]] = []
    for provider, info in data.items():
        models = info.get("models") if isinstance(info, dict) else None
        for model in models if isinstance(models, list) else ():
            window = _positive(model.get("contextWindow")) if isinstance(model, dict) else None
            if window and isinstance(model.get("id"), str):
                entries.append((provider, model["id"], window))
    return entries


@lru_cache(maxsize=4)
def _read(path: Path, mtime_ns: int, size: int) -> tuple[tuple[str, str, int], ...]:  # ruff: ignore[unused-function-argument]
    """A catalog's ``(provider, model, window)`` entries; ``mtime_ns`` and ``size`` key the cache (read on change)."""
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError) as exc:
        log.warning("model catalog not readable (%s): %s", path, exc)
        return ()
    if not isinstance(data, dict):
        return ()
    parse = _PARSERS.get(path.name, _opencode_entries)
    return tuple(parse(data))


_PARSERS = {"models-store.json": _pi_entries, "models_cache.json": _codex_entries}


def _entries(path: Path) -> tuple[tuple[str, str, int], ...]:
    try:
        stat = path.stat()
    except OSError:
        return ()
    return _read(path, stat.st_mtime_ns, stat.st_size)


def windows(catalogs: list[Path]) -> dict[str, int]:
    """Context windows by ``provider/model`` and by bare model id, from the catalogs found.

    For a bare id, Anthropic's entry wins, then the first catalog's: codex's comes first, so a bare OpenAI id (as
    codex records it) takes codex's window, not another tool's.
    """
    found: dict[str, int] = {}
    entries = [e for path in catalogs for e in _entries(path)]
    for provider, model, window in sorted(entries, key=lambda e: e[0] != _PREFERRED):
        found.setdefault(f"{provider}/{model}", window)
        found.setdefault(model, window)
    return found


def context_window(model: str | None, known: dict[str, int]) -> int | None:
    """The context window of ``model`` (``provider/model`` or a bare id), or ``None`` when no catalog knows it."""
    if not model:
        return None
    if _ONE_MILLION.search(model):
        return ONE_MILLION
    return known.get(model) or known.get(model.rpartition("/")[2])
