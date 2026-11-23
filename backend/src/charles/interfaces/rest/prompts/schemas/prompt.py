"""Prompts schemas."""

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from charles.interfaces.rest.schemas import UtcDatetime


class PromptIn(BaseModel):
    """A prompt's definition (the whole of it: create and replace)."""

    name: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=20000)
    use_for: str | None = Field(default=None, max_length=32)


class PromptOut(BaseModel):
    """A prompt, with the agents that use it and the prompts that include it (``{{> name}}``)."""

    id: int
    name: str
    body: str
    use_for: str | None
    used_by: list[str]
    included_by: list[str]
    version: int
    created_at: UtcDatetime
    updated_at: UtcDatetime


class RevisionOut(BaseModel):
    """A version of a prompt: its name and text then, and why (a restore says which version it brings back)."""

    model_config = ConfigDict(from_attributes=True)

    version: int
    name: str
    body: str
    reason: str | None
    created_at: UtcDatetime
