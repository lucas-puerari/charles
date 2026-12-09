"""Which client serves a provider kind, and whether its CLI is installed and logged in.

Both are the seams ``create_app`` takes (``integration_factory``, ``detector``); each delegates to the
provider's adapter (``registry``).
"""

import contextlib
from datetime import UTC
from datetime import datetime
from typing import Any

from charles.integrations import registry
from charles.integrations import runner
from charles.integrations.base import Integration
from charles.integrations.base import ProviderError


def default_factory(kind: str, config: dict[str, Any]) -> Integration:
    """Client for a provider kind."""
    return registry.adapter(kind).client(config)


def detect(kind: str, config: dict[str, Any]) -> dict[str, Any]:
    """Is the provider's CLI installed, and logged in? Never raises."""
    adapter = registry.adapter(kind)
    path = runner.which(adapter.cli)
    status: dict[str, Any] = {"installed": bool(path), "path": path, "version": None, "authenticated": False}
    status |= {"account": None, "error": None, "checked_at": datetime.now(UTC).isoformat()}
    if not path:
        status["error"] = f"{adapter.cli} is not installed"
        return status
    status["version"] = runner.version(adapter.cli)
    try:
        status |= adapter.identify(config)
    except ProviderError as exc:
        status["error"] = exc.message
        # Only a refused login is worth asking the CLI again (e.g. which hosts glab can use instead): a CLI that
        # hung or crashed would only hang or crash again, doubling the wait.
        if exc.code == "PROVIDER_AUTH":
            with contextlib.suppress(ProviderError):  # the first error already says what is wrong
                status |= adapter.unauthenticated(config)
        return status
    status["authenticated"] = True
    return status
