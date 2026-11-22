"""Insights schemas: usage per day, project, CLI and session over a period."""

from datetime import date

from pydantic import BaseModel
from pydantic import ConfigDict


class UsageRow(BaseModel):
    """Aggregated usage for a grouping key."""

    model_config = ConfigDict(from_attributes=True)

    key: str
    sessions: int = 0
    requests: int = 0
    turns: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cache_read: int = 0
    cache_write: int = 0
    cost: float = 0.0


class DailyUsage(UsageRow):
    """Usage on one day (``key`` is the ISO date)."""

    day: date


class TopSession(BaseModel):
    """A session ranked by context re-read cost in the period."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    cli: str
    title: str | None
    project_dir: str | None
    turns: int
    requests: int
    cache_read: int
    share: float


class Insights(BaseModel):
    """Usage overview for a period."""

    model_config = ConfigDict(from_attributes=True)

    days: int
    totals: UsageRow
    online: int
    daily: list[DailyUsage]
    by_project: list[UsageRow]
    by_cli: list[UsageRow]
    top_sessions: list[TopSession]
