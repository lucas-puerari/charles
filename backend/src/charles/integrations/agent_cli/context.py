"""What a model's context holds and what its tokens cost, from the model catalogs agent CLIs keep on this machine.

opencode caches models.dev (``{provider: {models: {id: {limit: {context}, cost}}}}``), pi keeps its own store
(``{provider: {models: [{id, contextWindow, cost}]}}``), codex caches OpenAI's (``{models: [{slug, context_window}]}``,
no prices). None is fetched: a model in none has no known window (the console then shows its tokens alone) and no
price (its cost stays 0). A bare id (Claude Code records ``claude-opus-5-5``, codex ``gpt-6.2-sol``) prefers the
model maker's entry, Anthropic's then OpenAI's, since other providers may resell the same model with a smaller
window or another price.
"""

from collections.abc import Mapping
from dataclasses import dataclass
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
_PREFERRED = ("anthropic", "openai")
PER_TOKENS = 1_000_000


@dataclass(frozen=True)
class Price:
    """What a model charges, in dollars per million tokens of each kind (the catalog's base tier)."""

    input: float
    output: float
    cache_read: float = 0.0
    cache_write: float = 0.0

    def cost(self, tokens_in: int, tokens_out: int, cache_read: int = 0, cache_write: int = 0) -> float:
        """The dollars of one request's tokens (``tokens_in`` without the cached part)."""
        spent = (
            tokens_in * self.input
            + tokens_out * self.output
            + cache_read * self.cache_read
            + cache_write * self.cache_write
        )
        return spent / PER_TOKENS


Entry = tuple[str, str, int | None, Price | None]


def _positive(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _rate(cost: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = cost.get(key)
        if isinstance(value, int | float) and not isinstance(value, bool) and value >= 0:
            return float(value)
    return None


def _price(cost: object) -> Price | None:
    """A catalog's ``cost`` object (models.dev's snake_case or pi's camelCase), when it has input and output."""
    if not isinstance(cost, dict):
        return None
    sent, out = _rate(cost, "input"), _rate(cost, "output")
    if sent is None or out is None:
        return None
    return Price(
        sent, out, _rate(cost, "cache_read", "cacheRead") or 0.0, _rate(cost, "cache_write", "cacheWrite") or 0.0
    )


def _opencode_entries(data: dict[str, Any]) -> list[Entry]:
    entries: list[Entry] = []
    for provider, info in data.items():
        models = info.get("models") if isinstance(info, dict) else None
        for model_id, model in (models or {}).items() if isinstance(models, dict) else ():
            if not isinstance(model, dict):
                continue
            limit = model.get("limit")
            window = _positive(limit.get("context")) if isinstance(limit, dict) else None
            entries.append((provider, model_id, window, _price(model.get("cost"))))
    return entries


def _codex_entries(data: dict[str, Any]) -> list[Entry]:
    models = data.get("models")
    entries: list[Entry] = []
    for model in models if isinstance(models, list) else ():
        if isinstance(model, dict) and isinstance(model.get("slug"), str):
            entries.append(("openai", model["slug"], _positive(model.get("context_window")), None))
    return entries


def _pi_entries(data: dict[str, Any]) -> list[Entry]:
    entries: list[Entry] = []
    for provider, info in data.items():
        models = info.get("models") if isinstance(info, dict) else None
        for model in models if isinstance(models, list) else ():
            if isinstance(model, dict) and isinstance(model.get("id"), str):
                entries.append(
                    (provider, model["id"], _positive(model.get("contextWindow")), _price(model.get("cost")))
                )
    return entries


@lru_cache(maxsize=4)
def _read(path: Path, mtime_ns: int, size: int) -> tuple[Entry, ...]:  # ruff: ignore[unused-function-parameter]
    """A catalog's ``(provider, model, window, price)`` entries; ``mtime_ns`` and ``size`` key the cache."""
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


def _entries(path: Path) -> tuple[Entry, ...]:
    try:
        stat = path.stat()
    except OSError:
        return ()
    return _read(path, stat.st_mtime_ns, stat.st_size)


def _ranked(catalogs: list[Path]) -> list[Entry]:
    """Every catalog's entries, the model makers' first (a stable sort: otherwise in the catalogs' order)."""
    entries = [e for path in catalogs for e in _entries(path)]
    return sorted(entries, key=lambda e: _PREFERRED.index(e[0]) if e[0] in _PREFERRED else len(_PREFERRED))


def windows(catalogs: list[Path]) -> dict[str, int]:
    """Context windows by ``provider/model`` and by bare model id, from the catalogs found.

    For a bare id, the model maker's entry wins, then the first catalog's: codex's comes first, so a bare OpenAI id
    (as codex records it) takes codex's window, not another tool's.
    """
    found: dict[str, int] = {}
    for provider, model, window, _ in _ranked(catalogs):
        if window is not None:
            found.setdefault(f"{provider}/{model}", window)
            found.setdefault(model, window)
    return found


def prices(catalogs: list[Path]) -> dict[str, Price]:
    """Prices by ``provider/model`` and by bare model id (the model maker's first), from the catalogs found."""
    found: dict[str, Price] = {}
    for provider, model, _, price in _ranked(catalogs):
        if price is not None:
            found.setdefault(f"{provider}/{model}", price)
            found.setdefault(model, price)
    return found


def lookup[T](model: str | None, known: Mapping[str, T]) -> T | None:
    """What ``known`` says of ``model`` (``provider/model`` or a bare id, ``[1m]`` aside), or ``None``."""
    if not model:
        return None
    base = _ONE_MILLION.sub("", model)
    return known.get(base) or known.get(base.rpartition("/")[2])


def context_window(model: str | None, known: dict[str, int]) -> int | None:
    """The context window of ``model`` (``provider/model`` or a bare id), or ``None`` when no catalog knows it."""
    if model and _ONE_MILLION.search(model):
        return ONE_MILLION
    return lookup(model, known)
