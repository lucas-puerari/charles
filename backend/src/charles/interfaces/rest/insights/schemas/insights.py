"""Insights schemas: usage per day, project, CLI, model and session, runs, inbox and decisions over a period."""

from datetime import date
from datetime import datetime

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
    seconds: float | None


class RunDay(BaseModel):
    """Runs created on one local day, by how they ended."""

    model_config = ConfigDict(from_attributes=True)

    day: date
    done: int
    failed: int


class RunGroup(BaseModel):
    """Runs of one agent."""

    model_config = ConfigDict(from_attributes=True)

    key: str
    runs: int
    failed: int
    cost: float
    median_seconds: float | None


class PromptVersionRuns(BaseModel):
    """Runs made with one version of a prompt."""

    model_config = ConfigDict(from_attributes=True)

    prompt: str
    version: int
    runs: int
    failed: int


class FailedRun(BaseModel):
    """A failed run and its reason."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    agent: str | None
    finished_at: datetime | None
    result: str | None
    seconds: float | None


class RunInsights(BaseModel):
    """How the runs created in the period went."""

    model_config = ConfigDict(from_attributes=True)

    runs: int
    done: int
    failed: int
    active: int
    scheduled: int
    cost: float
    median_seconds: float | None
    median_wait_seconds: float | None
    daily: list[RunDay]
    by_agent: list[RunGroup]
    by_prompt: list[PromptVersionRuns]
    recent_failures: list[FailedRun]


class KindFlow(BaseModel):
    """Inbox items of one kind: arrived and resolved in the period, open now."""

    model_config = ConfigDict(from_attributes=True)

    kind: str
    arrived: int
    resolved: int
    open: int


class InboxInsights(BaseModel):
    """How the inbox moved in the period."""

    model_config = ConfigDict(from_attributes=True)

    arrived: int
    resolved: int
    open: int
    median_open_seconds: float | None
    by_kind: list[KindFlow]


class DecisionInsights(BaseModel):
    """Decisions agents asked for in the period."""

    model_config = ConfigDict(from_attributes=True)

    asked: int
    resolved: int
    open: int
    median_resolve_seconds: float | None


class Insights(BaseModel):
    """Overview of a period: agent usage, runs, the inbox and decisions."""

    model_config = ConfigDict(from_attributes=True)

    start: date
    end: date
    days: int
    totals: UsageRow
    previous: UsageRow
    online: int
    daily: list[DailyUsage]
    by_project: list[UsageRow]
    by_cli: list[UsageRow]
    by_model: list[UsageRow]
    top_sessions: list[TopSession]
    runs: RunInsights
    inbox: InboxInsights
    decisions: DecisionInsights


class StepOut(BaseModel):
    """One step of a run: what it was, and whether and how it failed."""

    model_config = ConfigDict(from_attributes=True)

    category: str
    failed: bool
    signature: str | None


class AgentPatternsOut(BaseModel):
    """How one agent's runs went step by step."""

    model_config = ConfigDict(from_attributes=True)

    agent: str
    runs: int
    median_steps: float
    steps: int
    failed_steps: int
    repeated_failures: int
    handed_back: int
    fix_loops: int


class FailureSignatureOut(BaseModel):
    """A failure seen in the period's runs."""

    model_config = ConfigDict(from_attributes=True)

    signature: str
    count: int
    runs: int
    agents: list[str]
    last_run_id: int


class RunTrajectoryOut(BaseModel):
    """One run's steps (``total`` counts those beyond the ones listed)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    agent: str | None
    status: str
    finished_at: datetime | None
    seconds: float | None
    session_id: int
    total: int
    steps: list[StepOut]


class TrajectoriesOut(BaseModel):
    """Step patterns across the period's finished runs."""

    model_config = ConfigDict(from_attributes=True)

    runs: int
    unreadable: int
    by_agent: list[AgentPatternsOut]
    signatures: list[FailureSignatureOut]
    recent: list[RunTrajectoryOut]
