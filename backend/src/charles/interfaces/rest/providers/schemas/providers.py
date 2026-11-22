"""Provider schemas."""

from typing import Any

from pydantic import BaseModel
from pydantic import Field

from charles.interfaces.rest.schemas import UtcDatetime


class CliStatus(BaseModel):
    """What Charles found about the provider's CLI."""

    installed: bool = False
    path: str | None = None
    version: str | None = None
    authenticated: bool = False
    account: str | None = None
    error: str | None = None
    hosts: list[str] = Field(default_factory=list)
    checked_at: str | None = None


class ProviderOut(BaseModel):
    """One provider card."""

    kind: str
    name: str
    category: str
    cli: str
    description: str
    install_hint: str
    login_hint: str
    cli_status: CliStatus
    config: dict[str, Any]
    config_problem: str | None
    enabled: bool
    active: bool
    poll_seconds: int
    last_sync_at: UtcDatetime
    last_error: str | None
    open_items: int
    rate_limit: str | None
    rate_used: int
    rate_env: str
    brand: str
    # What it reads (a host, a database, a page), once chosen or learned at login.
    workspace: str | None


class Category(BaseModel):
    """A group of providers."""

    key: str
    label: str
    providers: list[ProviderOut]


class ProviderPatch(BaseModel):
    """Turn a provider on or off, or change its settings."""

    enabled: bool | None = None
    config: dict[str, Any] | None = None
    poll_seconds: int | None = Field(default=None, ge=30, le=86400)


class ItemKindOut(BaseModel):
    """A kind of inbox item: how it is named, and what a session started from it does."""

    key: str
    label: str
    session_label: str
