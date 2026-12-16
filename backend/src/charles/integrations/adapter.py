"""What Charles does with one provider through its CLI: the contract every provider adapter implements.

The catalog (``modules/providers/domain/catalog.py``) says what a provider is; an adapter does the work:
its client, how its CLI login is checked, the fast actions its items offer and how they run, how its items
read in the inbox, and the threads agents can leave a decision on. Defaults are "nothing": a provider that
only polls implements :meth:`Adapter.client` and :meth:`Adapter.identify`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Any

from charles.core.exceptions import DomainValidationError
from charles.integrations.base import Integration
from charles.integrations.base import Thread
from charles.integrations.base import ThreadWording

_SHORT_REF = re.compile(r"([!#]\d+)$")


@dataclass(frozen=True)
class ItemRef:
    """The inbox item an action runs on: its kind, the provider's reference and what the provider reported."""

    kind: str
    ref: str
    payload: Mapping[str, Any]


@dataclass(frozen=True)
class Presentation:
    """How an item reads in the inbox.

    ``short_ref``: "!12", "#7", "MRCV2-3". ``group_key``: puts the items of one change request (one per
    problem) on one row.
    """

    short_ref: str | None = None
    group_key: str | None = None


class Adapter:
    """A provider's CLI work. Subclasses override what their provider supports.

    ``cli``: the command it runs (the catalog spec names the same one, for the console).
    """

    cli: str
    thread_wording: ThreadWording | None = None

    def client(self, config: dict[str, Any]) -> Integration:
        """The client that polls the provider with its runtime config."""
        raise NotImplementedError

    def identify(self, config: dict[str, Any]) -> dict[str, Any]:
        """The account behind the CLI login (``account``, and what detection learns: ``host``, ``user_id``).

        Raises:
            ProviderError: The CLI is not logged in (``PROVIDER_AUTH``) or fails.
        """
        raise NotImplementedError

    def unauthenticated(self, config: dict[str, Any]) -> dict[str, Any]:  # ruff: ignore[unused-method-parameter] - for subclasses
        """What the CLI status shows when the login failed (the hosts it is logged in to, if any)."""
        return {}

    def actions(self, kind: str, payload: Mapping[str, Any]) -> list[str]:  # ruff: ignore[unused-method-parameter] - for subclasses
        """Fast actions that apply to an item of ``kind`` in the state its payload describes."""
        return []

    def perform(
        self,
        item: ItemRef,  # ruff: ignore[unused-method-parameter] - for subclasses
        action: str,
        config: dict[str, Any],  # ruff: ignore[unused-method-parameter]
        *,
        status: str | None,  # ruff: ignore[unused-method-parameter]
        text: str | None,  # ruff: ignore[unused-method-parameter]
    ) -> None:
        """Run ``action`` (one of :meth:`actions`) on the item through the CLI, as the user."""
        raise DomainValidationError(f"{action!r} is not available for this item")

    def statuses(self, config: dict[str, Any]) -> list[str]:  # ruff: ignore[unused-method-parameter] - for subclasses
        """The statuses ``set_status`` can move an item to."""
        return []

    def present(self, kind: str, ref: str, payload: Mapping[str, Any]) -> Presentation:  # ruff: ignore[unused-method-parameter]
        """How the item reads in the inbox."""
        return Presentation()

    def parse_thread(self, url: str) -> Thread | None:  # ruff: ignore[unused-method-parameter] - for subclasses
        """The discussion thread ``url`` points to, canonical, when it is one of this provider's."""
        return None


def short_ref(ref: str) -> str | None:
    """The trailing ``!12`` or ``#12`` of a code host reference, if it has one."""
    match = _SHORT_REF.search(ref)
    return match.group(1) if match else None
