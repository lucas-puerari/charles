"""Agents schemas."""

from pydantic import BaseModel
from pydantic import Field

from charles.interfaces.rest.schemas import UtcDatetime


class AgentIn(BaseModel):
    """An agent's definition (the whole of it: create and replace)."""

    name: str = Field(min_length=1, max_length=100)
    cli: str = Field(min_length=1, max_length=32)
    prompt_id: int
    model: str | None = Field(default=None, max_length=200)
    effort: str | None = Field(default=None, max_length=32)
    allowed_tools: list[str] = Field(default_factory=list, max_length=50)


class AgentOut(BaseModel):
    """An agent, with the name of its prompt."""

    id: int
    name: str
    cli: str
    prompt_id: int
    prompt_name: str
    model: str | None
    effort: str | None
    allowed_tools: list[str]
    created_at: UtcDatetime
    updated_at: UtcDatetime
