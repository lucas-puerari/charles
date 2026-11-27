"""Runtime settings, overridable with ``CHARLES_*`` environment variables."""

from functools import lru_cache
import os
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import AliasChoices
from pydantic import Field
from pydantic_settings import BaseSettings
from pydantic_settings import SettingsConfigDict

if TYPE_CHECKING:
    from charles.integrations.ratelimit import Limit

# The agent CLIs Charles reads sessions of and can start (each can be turned off in Integrations, CLIs).
AGENT_CLIS = ("claude", "codex", "opencode", "pi")


class Settings(BaseSettings):
    """Charles configuration.

    Every path defaults to the standard location of the tool it belongs to, so a
    fresh install works without any configuration.
    """

    model_config = SettingsConfigDict(env_prefix="CHARLES_")

    home: Path = Path.home() / ".charles"
    host: str = "127.0.0.1"
    port: int = 7777
    # A non-loopback ``host`` is refused at startup unless this is set (CHARLES_ALLOW_REMOTE=1).
    allow_remote: bool = False

    claude_dir: Path = Path.home() / ".claude"
    opencode_db: Path = Path.home() / ".local" / "share" / "opencode" / "opencode.db"
    # The model catalog opencode caches (models.dev): each model's context window.
    opencode_models: Path = Path.home() / ".cache" / "opencode" / "models.json"
    pi_dir: Path = Path.home() / ".pi" / "agent"
    # Codex's home (``CODEX_HOME``, else ``~/.codex``): its rollouts and its model catalog.
    codex_dir: Path = Field(default_factory=lambda: Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"))

    # Days after which the archived transcript of a session the console does not show is dropped (0: kept forever).
    # The sessions Charles started keep theirs.
    transcript_retention_days: int = Field(default=180, ge=0)

    live_interval_s: float = 2.0
    scan_interval_s: float = 15.0
    provider_check_s: float = 10.0
    # Runs (sessions and schedules) at the same time; more wait in the queue.
    max_concurrent_runs: int = Field(default=5, ge=1, le=20)

    # Max CLI calls per service: "<calls>/<unit>" (s, m, h, d), e.g. "600/h", or "off". GitLab and Notion have
    # their own variables; any other bucket is set in ``CHARLES_RATE_LIMITS`` (JSON, e.g. '{"github": "4000/h"}').
    # Unset, a bucket takes its provider's default from the catalog.
    rate_limit_gitlab: str | None = None
    rate_limit_notion: str | None = None
    rate_limits_extra: dict[str, str] = Field(
        default_factory=dict, validation_alias=AliasChoices("CHARLES_RATE_LIMITS", "rate_limits_extra")
    )

    def rate_limits(self) -> dict[str, "Limit | None"]:
        """Parsed limits per service bucket (raises ``ValueError`` on a malformed value)."""
        from charles.integrations.ratelimit import parse  # ruff: ignore[import-outside-top-level]
        from charles.modules.providers.domain.catalog import CATALOG  # ruff: ignore[import-outside-top-level]

        named = {"gitlab": self.rate_limit_gitlab, "notion": self.rate_limit_notion}
        defaults = {s.bucket: s.rate_limit for s in CATALOG}
        return {
            bucket: parse(named.get(bucket) or self.rate_limits_extra.get(bucket) or default)
            for bucket, default in defaults.items()
        }

    @staticmethod
    def rate_limit_env(bucket: str) -> str:
        """The environment variable that sets ``bucket``'s limit."""
        return f"CHARLES_RATE_LIMIT_{bucket.upper()}" if bucket in {"gitlab", "notion"} else "CHARLES_RATE_LIMITS"

    @property
    def model_catalogs(self) -> list[Path]:
        """The model catalogs the agent CLIs keep: context windows and prices (``agent_cli.context``)."""
        return [self.codex_dir / "models_cache.json", self.opencode_models, self.pi_dir / "models-store.json"]

    @property
    def db_path(self) -> Path:
        """SQLite database file."""
        return self.home / "charles.db"

    @property
    def token_path(self) -> Path:
        """Local API token file (mode 0600)."""
        return self.home / "token"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
