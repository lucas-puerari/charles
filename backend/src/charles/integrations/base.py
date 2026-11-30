"""Common shape of provider clients: deterministic fetch, no LLM."""

from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field
from typing import Any
from typing import Protocol

from charles.core.exceptions import BaseError


class ProviderError(BaseError):
    """The external service failed or rejected the credential."""

    def __init__(self, message: str, code: str = "PROVIDER_ERROR") -> None:
        """Keep a stable code (``PROVIDER_AUTH``, ``PROVIDER_ERROR`` or ``PROVIDER_INTERRUPTED``)."""
        super().__init__(message, code)


@dataclass(frozen=True)
class Found:
    """One thing a provider says needs attention right now."""

    kind: str
    ref: str
    title: str
    url: str | None = None
    project: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


class Integration(Protocol):
    """A provider client."""

    def whoami(self) -> str:
        """Validate the credential; return the account name."""

    def fetch(self) -> list[Found]:
        """Everything that currently needs attention."""


# The seams of ``create_app(integration_factory=..., detector=...)``: tests pass fakes.
type Factory = Callable[[str, dict[str, Any]], Integration]
"""The client of a provider kind, given its runtime config."""
type Detector = Callable[[str, dict[str, Any]], dict[str, Any]]
"""Whether a provider kind's CLI is installed and logged in (never raises)."""


@dataclass(frozen=True)
class Thread:
    """A provider's discussion thread as its adapter parses it: same thread, same ``key``, whatever the URL.

    ``source``: the provider kind whose adapter parsed it. ``ref``: what it is about (``group/project!iid``).
    """

    source: str
    project: str
    ref: str
    url: str
    key: str


@dataclass(frozen=True)
class ThreadWording:
    """How a provider names its threads in a run's prompt, and the work that publishes an answer there."""

    noun: str
    work: str
