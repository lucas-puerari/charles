"""Tasks read side: runs, and how runs went over a period."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from datetime import datetime
from statistics import median
from typing import Any

from sqlalchemy import case
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.core.time import aware
from charles.database.orm.tables.agent import agent_table
from charles.database.orm.tables.prompt import prompt_table
from charles.database.orm.tables.session import agent_session_table
from charles.database.orm.tables.task import task_table
from charles.modules.tasks.domain.model import Task


def latest_runs_for_items(session: Session, item_ids: list[int]) -> dict[int, Task]:
    """The highest-id run for each requested item that has one."""
    if not item_ids:
        return {}
    latest = (
        select(func.max(task_table.c.id).label("id"))
        .where(task_table.c.source_item_id.in_(item_ids))
        .group_by(task_table.c.source_item_id)
        .subquery()
    )
    runs = session.scalars(select(Task).join(latest, task_table.c.id == latest.c.id))
    return {run.source_item_id: run for run in runs if run.source_item_id is not None}


def runs_for_item(session: Session, item_id: int) -> list[Task]:
    """Every run started from the inbox item, oldest first."""
    query = select(Task).where(task_table.c.source_item_id == item_id).order_by(task_table.c.id)
    return list(session.scalars(query))


def get_run(session: Session, run_id: int) -> Task:
    """A run by id.

    Raises:
        NotFoundError: No such run.
    """
    run = session.get(Task, run_id)
    if run is None:
        raise NotFoundError("Run not found")
    return run


def last_run_of_schedule(session: Session, schedule_id: int) -> Task | None:
    """The schedule's latest run, if any."""
    query = select(Task).where(task_table.c.schedule_id == schedule_id).order_by(task_table.c.id.desc()).limit(1)
    return session.scalar(query)


def run_counts_of_schedule(session: Session, schedule_id: int) -> tuple[int, int]:
    """``(runs, failed runs)`` of the schedule."""
    failed = func.coalesce(func.sum(case((task_table.c.status == "failed", 1), else_=0)), 0)
    query = select(func.count(task_table.c.id), failed).where(task_table.c.schedule_id == schedule_id)
    runs, failures = session.execute(query).one()
    return int(runs), int(failures)


def busy_schedules(session: Session) -> frozenset[int]:
    """The schedules with a run queued or running."""
    query = select(task_table.c.schedule_id).where(
        task_table.c.schedule_id.is_not(None), task_table.c.status.in_(("queued", "running"))
    )
    return frozenset(session.scalars(query))


def find_run(session: Session, run_id: int) -> Task | None:
    """The run, if it still exists."""
    return session.get(Task, run_id)


# --------------------------------------------------------------------------------------------- insights

TOP = 10
RECENT_FAILURES = 5
NO_AGENT = "No agent"
ACTIVE_STATUSES = ("queued", "running")


@dataclass(frozen=True)
class RunDay:
    """Runs created on one local day, by how they ended (active ones are in neither)."""

    day: date
    done: int
    failed: int


@dataclass(frozen=True)
class RunGroup:
    """Runs of one agent: how many, how many failed, their sessions' cost (to date) and median duration."""

    key: str
    runs: int
    failed: int
    cost: float
    median_seconds: float | None


@dataclass(frozen=True)
class PromptVersionRuns:
    """Runs made with one version of a prompt, and how many failed."""

    prompt: str
    version: int
    runs: int
    failed: int


@dataclass(frozen=True)
class FailedRun:
    """A run that failed, with its reason."""

    id: int
    title: str
    agent: str | None
    finished_at: datetime | None
    result: str | None
    seconds: float | None
    """Claimed to finished: how long it ran, not counting the wait in the queue."""


@dataclass(frozen=True)
class RunInsights:
    """Runs created since a moment: outcomes, durations (claimed to finished), cost, per day, agent and prompt."""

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


def _seconds(start: datetime | None, end: datetime | None) -> float | None:
    return None if start is None or end is None else (end - start).total_seconds()


def _median(values: Iterable[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return median(present) if present else None


def _cost(rows: Iterable[Any]) -> float:
    """The cost of the runs' sessions, each once: runs resumed after a proposal share their session."""
    return float(sum({r.session_id: r.cost or 0.0 for r in rows if r.session_id is not None}.values()))


def _daily(rows: Iterable[Any]) -> list[RunDay]:
    days: dict[date, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        counts = days[aware(r.created_at).astimezone().date()]  # local days, as the usage per day
        if r.status in {"done", "failed"}:
            counts[r.status == "failed"] += 1
    return [RunDay(day=d, done=c[0], failed=c[1]) for d, c in sorted(days.items())]


def _by_agent(rows: Iterable[Any]) -> list[RunGroup]:
    groups: dict[str, list[Any]] = defaultdict(list)
    for r in rows:
        groups[r.agent or NO_AGENT].append(r)
    out = [
        RunGroup(
            key=key,
            runs=len(runs),
            failed=sum(r.status == "failed" for r in runs),
            cost=_cost(runs),
            median_seconds=_median(_seconds(r.claimed_at, r.finished_at) for r in runs),
        )
        for key, runs in groups.items()
    ]
    return sorted(out, key=lambda g: (-g.runs, g.key))[:TOP]


def _by_prompt(rows: Iterable[Any]) -> list[PromptVersionRuns]:
    versions: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        if r.prompt is not None and r.prompt_version is not None:
            counts = versions[r.prompt, r.prompt_version]
            counts[0] += 1
            counts[1] += r.status == "failed"
    ranked = sorted(versions.items(), key=lambda kv: (kv[0][0], -kv[0][1]))
    return [PromptVersionRuns(prompt=p, version=v, runs=c[0], failed=c[1]) for (p, v), c in ranked][:TOP]


def run_insights(session: Session, since: datetime, until: datetime) -> RunInsights:
    """How the runs created from ``since`` to ``until`` (excluded) went; ``active`` counts those still going."""
    t, a, p, s = task_table.c, agent_table.c, prompt_table.c, agent_session_table.c
    rows = session.execute(
        select(
            t.id,
            t.title,
            t.status,
            t.schedule_id,
            t.session_id,
            t.prompt_version,
            t.result,
            t.created_at,
            t.claimed_at,
            t.finished_at,
            a.name.label("agent"),
            p.name.label("prompt"),
            s.cost.label("cost"),
        )
        .outerjoin(agent_table, a.id == t.agent_id)
        .outerjoin(prompt_table, p.id == t.prompt_id)
        .outerjoin(agent_session_table, s.id == t.session_id)
        .where(t.created_at >= since, t.created_at < until)
        .order_by(t.id)
    ).all()
    failures = [r for r in rows if r.status == "failed"][-RECENT_FAILURES:]
    return RunInsights(
        runs=len(rows),
        done=sum(r.status == "done" for r in rows),
        failed=sum(r.status == "failed" for r in rows),
        active=sum(r.status in ACTIVE_STATUSES for r in rows),
        scheduled=sum(r.schedule_id is not None for r in rows),
        cost=_cost(rows),
        median_seconds=_median(_seconds(r.claimed_at, r.finished_at) for r in rows),
        median_wait_seconds=_median(_seconds(r.created_at, r.claimed_at) for r in rows),
        daily=_daily(rows),
        by_agent=_by_agent(rows),
        by_prompt=_by_prompt(rows),
        recent_failures=[
            FailedRun(
                id=r.id,
                title=r.title,
                agent=r.agent,
                finished_at=aware(r.finished_at),
                result=r.result,
                seconds=_seconds(r.claimed_at, r.finished_at),
            )
            for r in reversed(failures)
        ],
    )


@dataclass(frozen=True)
class FinishedRun:
    """A run that ended, with where its session's conversation is read from."""

    id: int
    title: str
    agent: str | None
    status: str
    finished_at: datetime | None
    seconds: float | None
    """Claimed to finished, as for :class:`FailedRun`."""
    session_id: int
    cli: str
    source_path: str | None
    external_id: str


def finished_runs(session: Session, since: datetime, until: datetime) -> list[FinishedRun]:
    """Runs created from ``since`` to ``until`` (excluded) that ended with a session, the latest per session.

    Resumed runs share a session: its latest run stands for it.
    """
    t, a, s = task_table.c, agent_table.c, agent_session_table.c
    rows = session.execute(
        select(
            t.id,
            t.title,
            t.status,
            t.claimed_at,
            t.finished_at,
            t.session_id,
            a.name.label("agent"),
            s.cli,
            s.source_path,
            s.external_id,
        )
        .join(agent_session_table, s.id == t.session_id)
        .outerjoin(agent_table, a.id == t.agent_id)
        .where(t.created_at >= since, t.created_at < until, t.status.in_(("done", "failed")))
        .order_by(t.id)
    ).all()
    latest = {r.session_id: r for r in rows}
    return [
        FinishedRun(
            id=r.id,
            title=r.title,
            agent=r.agent,
            status=r.status,
            finished_at=aware(r.finished_at),
            seconds=_seconds(r.claimed_at, r.finished_at),
            session_id=r.session_id,
            cli=r.cli,
            source_path=r.source_path,
            external_id=r.external_id,
        )
        for r in sorted(latest.values(), key=lambda r: r.id)
    ]
