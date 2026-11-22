"""Time helpers shared across contexts."""

from datetime import UTC
from datetime import datetime
from typing import overload


@overload
def aware(ts: datetime) -> datetime: ...


@overload
def aware(ts: None) -> None: ...


def aware(ts: datetime | None) -> datetime | None:
    """Re-attach UTC: SQLite drops tzinfo on read and Charles stores only UTC."""
    if ts is not None and ts.tzinfo is None:
        return ts.replace(tzinfo=UTC)
    return ts
