"""The adapter of each provider kind, and the lookups core modules make through it.

Core modules never name a provider: they ask this registry, keyed by the provider kind of the catalog
(``modules/providers/domain/catalog.py``). Adding a provider is one entry here and one in the catalog.
"""

from collections.abc import Callable
from collections.abc import Mapping
from typing import Any

from charles.integrations.adapter import Adapter
from charles.integrations.adapter import Presentation
from charles.integrations.base import ProviderError
from charles.integrations.base import Thread
from charles.integrations.base import ThreadWording
from charles.integrations.github.adapter import GitHubAdapter
from charles.integrations.gitlab.adapter import GitLabAdapter
from charles.integrations.notion.adapter import NotionDocsAdapter
from charles.integrations.notion.adapter import NotionTasksAdapter

ADAPTERS: dict[str, Adapter] = {
    "gitlab": GitLabAdapter(),
    "github": GitHubAdapter(),
    "notion_tasks": NotionTasksAdapter(),
    "notion_docs": NotionDocsAdapter(),
}


def register(kind: str, adapter: Adapter) -> Callable[[], None]:
    """Add the adapter of a provider kind; returns the function that removes it (see ``catalog.register``)."""
    ADAPTERS[kind] = adapter

    def unregister() -> None:
        ADAPTERS.pop(kind, None)

    return unregister


def adapter(kind: str) -> Adapter:
    """The adapter of a provider kind.

    Raises:
        ProviderError: No adapter for it.
    """
    found = ADAPTERS.get(kind)
    if found is None:
        raise ProviderError(f"No adapter for provider {kind!r}")
    return found


class ItemRules:
    """The inbox's port for the fast actions of an item, answered by its provider's adapter."""

    def actions(self, source: str, kind: str, payload: Mapping[str, Any]) -> list[str]:
        """Fast actions of an item; none when its provider has no adapter anymore."""
        found = ADAPTERS.get(source)
        return found.actions(kind, payload) if found else []


ITEM_RULES = ItemRules()


def present(source: str, kind: str, ref: object, payload: Mapping[str, Any]) -> Presentation:
    """How an item reads in the inbox (nothing special when its provider has no adapter anymore)."""
    found = ADAPTERS.get(source)
    return found.present(kind, str(ref or ""), payload) if found else Presentation()


def parse_thread(url: str) -> Thread | None:
    """The thread ``url`` points to, parsed by the first adapter that knows it."""
    return next((t for a in ADAPTERS.values() if (t := a.parse_thread(url.strip())) is not None), None)


def thread_wording(kind: str) -> ThreadWording | None:
    """How the threads of a provider kind are named and answered in a run's prompt (``None``: the generic way)."""
    found = ADAPTERS.get(kind)
    return found.thread_wording if found else None
