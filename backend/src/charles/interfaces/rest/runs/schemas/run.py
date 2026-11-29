"""Runs schemas."""

from pydantic import BaseModel
from pydantic import Field

from charles.interfaces.rest.schemas import UtcDatetime
from charles.modules.tasks.domain.model import Task


class RunOut(BaseModel):
    """A session Charles started for an inbox item."""

    id: int
    cli: str | None
    status: str
    session_id: int | None
    agent_id: int | None
    prompt_id: int | None
    prompt_version: int | None
    created_at: UtcDatetime
    finished_at: UtcDatetime
    result: str | None


def run_out(t: Task) -> RunOut:
    """The run as shown on its inbox item."""
    return RunOut.model_validate({k: getattr(t, k) for k in RunOut.model_fields})


class RunIn(BaseModel):
    """Start a session on an inbox item."""

    title: str = Field(min_length=1, max_length=300)
    prompt: str = Field(min_length=1, max_length=20000)
    project_dir: str = Field(min_length=1, max_length=1024)
    cli: str = Field(min_length=1, max_length=32)
    source_item_id: int | None = None
    agent_id: int | None = None
    model: str | None = Field(default=None, max_length=200)
    effort: str | None = Field(default=None, max_length=32)


class CleanIn(BaseModel):
    """The head commit a review read and found nothing to report on."""

    sha: str = Field(min_length=40, max_length=40)


class ModelOut(BaseModel):
    """A model a CLI can run; ``id`` is what its model flag takes."""

    id: str
    label: str
    provider: str | None


class AgentCliStatus(BaseModel):
    """An agent CLI: turned on or off in Charles, and (when on) its installation and local credentials."""

    cli: str
    enabled: bool = True
    installed: bool
    configured: bool
    path: str | None


class CliSwitchIn(BaseModel):
    """Turn an agent CLI on or off."""

    enabled: bool


class EffortOut(BaseModel):
    """The reasoning effort levels a CLI takes; ``custom``: other words are accepted too (provider-specific)."""

    cli: str
    levels: list[str]
    custom: bool
