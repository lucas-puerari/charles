"""Models an agent CLI can run: what the CLI lists, plus the models already seen in its sessions.

Claude Code has no list command, so it offers its aliases. Listing is not a provider call: it never
counts against rate limits. A CLI that is missing, fails or hangs only leaves its list shorter.
"""

from collections.abc import Callable
from collections.abc import Iterable
from dataclasses import dataclass
import json
import logging
import re
import threading
import time

from charles.core.exceptions import DomainValidationError
from charles.integrations import runner as cli
from charles.integrations.agent_cli.launcher import RUN_TEMPLATES
from charles.integrations.base import ProviderError

log = logging.getLogger(__name__)

CACHE_SECONDS = 600
LIST_TIMEOUT = 30
MODEL_MAX = 200
_MODEL_ID = re.compile(r"[^\s-]\S*")
_LISTED_ID = re.compile(r"[^\s/]+/\S+")


@dataclass(frozen=True)
class ModelOption:
    """A model to pick: ``id`` is what the CLI's model flag takes."""

    id: str
    label: str
    provider: str | None


CLAUDE_ALIASES = [
    ModelOption(alias, f"{alias.capitalize()} (latest)", "Aliases") for alias in ("fable", "opus", "sonnet", "haiku")
]
ALIASES: dict[str, list[ModelOption]] = {"claude": CLAUDE_ALIASES}
LIST_COMMANDS: dict[str, list[str]] = {
    "opencode": ["opencode", "models"],
    "pi": ["pi", "--list-models"],
    "codex": ["codex", "debug", "models"],
}
HISTORY_PROVIDER: dict[str, str] = {"claude": "anthropic", "codex": "OpenAI"}


def clean(value: str | None) -> str | None:
    """Strip a model id; blank means the CLI's default (``None``). It must not look like a flag."""
    model = (value or "").strip()
    if not model:
        return None
    if len(model) > MODEL_MAX or not _MODEL_ID.fullmatch(model):
        raise DomainValidationError(f"Invalid model {model!r}: one word, not starting with '-', at most {MODEL_MAX}")
    return model


def split_id(model_id: str) -> ModelOption:
    """``provider/model`` to an option labelled with the model name; no provider without a slash."""
    provider, slash, name = model_id.partition("/")
    return ModelOption(model_id, name, provider) if slash else ModelOption(model_id, model_id, None)


def parse_opencode(output: str) -> list[ModelOption]:
    """``opencode models``: one ``provider/model`` per line."""
    return [split_id(line.strip()) for line in output.splitlines() if _LISTED_ID.fullmatch(line.strip())]


def parse_pi(output: str) -> list[ModelOption]:
    """``pi --list-models``: a table whose first two columns are provider and model, after a header."""
    options = []
    for line in output.splitlines():
        columns = line.split()
        if len(columns) < 2 or columns[0] == "provider":  # ruff: ignore[magic-value-comparison]
            continue
        options.append(ModelOption(f"{columns[0]}/{columns[1]}", columns[1], columns[0]))
    return options


def parse_codex(output: str) -> list[ModelOption]:
    """``codex debug models``: its catalog as JSON; the models its picker lists (others are hidden)."""
    try:
        catalog = json.loads(output)
    except ValueError:
        return []
    models = catalog.get("models") if isinstance(catalog, dict) else None
    options = []
    for model in models if isinstance(models, list) else ():
        slug = model.get("slug") if isinstance(model, dict) else None
        if isinstance(slug, str) and _MODEL_ID.fullmatch(slug) and model.get("visibility") == "list":
            name = model.get("display_name")
            options.append(ModelOption(slug, name if isinstance(name, str) and name else slug, "OpenAI"))
    return options


PARSERS: dict[str, Callable[[str], list[ModelOption]]] = {
    "opencode": parse_opencode,
    "pi": parse_pi,
    "codex": parse_codex,
}


def seen(cli_name: str, models: Iterable[str]) -> list[ModelOption]:
    """The models already seen in the CLI's sessions, as options (``sessions.views.models_seen``)."""
    provider = HISTORY_PROVIDER.get(cli_name)
    return [ModelOption(model, model, provider) if provider else split_id(model) for model in models if model]


class ModelCatalog:
    """Lists models per CLI, caching each CLI's own listing for ``CACHE_SECONDS`` (failures too)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Bind the clock (tests pass a fake one)."""
        self.clock = clock
        self._cache: dict[str, tuple[float, list[ModelOption]]] = {}
        self._lock = threading.Lock()

    def listed(self, cli_name: str) -> list[ModelOption]:
        """What the CLI itself offers (aliases, or its list command's output), cached."""
        at = self.clock()
        with self._lock:
            cached = self._cache.get(cli_name)
            if cached is not None and at < cached[0]:
                return cached[1]
        options = list(ALIASES.get(cli_name, []))
        argv = LIST_COMMANDS.get(cli_name)
        if argv is not None:
            try:
                options += PARSERS[cli_name](cli.run(argv, timeout=LIST_TIMEOUT))
            except (ProviderError, OSError) as exc:
                log.warning("cannot list %s models: %s", cli_name, exc)
        with self._lock:
            self._cache[cli_name] = (at + CACHE_SECONDS, options)
        return options

    def available(self, cli_name: str, models_seen: Iterable[str]) -> list[ModelOption]:
        """Models for a CLI Charles can start, sorted by provider then id, without duplicates.

        ``models_seen``: the models of its sessions (``sessions.views.models_seen``).
        """
        if cli_name not in RUN_TEMPLATES:
            raise DomainValidationError(f"Charles can start: {', '.join(RUN_TEMPLATES)}")
        options: dict[str, ModelOption] = {}
        for option in self.listed(cli_name) + seen(cli_name, models_seen):
            options.setdefault(option.id, option)
        return sorted(options.values(), key=lambda o: (o.provider or "", o.id))
