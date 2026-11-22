"""UTC time: Charles stores only UTC, and SQLite drops the timezone on read."""

from datetime import UTC
from datetime import datetime


def now() -> datetime:
    """Current UTC time."""
    return datetime.now(UTC)


def as_utc(ts: datetime) -> datetime:
    """``ts`` with UTC attached when it has no timezone (as read back from SQLite)."""
    return ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts
