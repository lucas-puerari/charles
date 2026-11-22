"""Wire schemas (snake_case, as in lcs-template)."""

from datetime import UTC
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator
from pydantic import BaseModel


def _utc(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; Charles stores UTC, so say so on the wire."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


UtcDatetime = Annotated[datetime | None, AfterValidator(_utc)]


class ErrorResponse(BaseModel):
    """Body of every application error."""

    detail: str
    code: str
