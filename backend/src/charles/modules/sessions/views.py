"""Sessions read side: the sessions list, one session, the ingest cursors, the archived transcripts and the insights."""

from collections.abc import Callable
from collections.abc import Iterable
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import cast

from sqlalchemy import ColumnElement
from sqlalchemy import Select
from sqlalchemy import and_
from sqlalchemy import exists
from sqlalchemy import false
from sqlalchemy import func
from sqlalchemy import not_
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.database.orm.tables.session import agent_session_table
from charles.database.orm.tables.session import session_transcript_chunk_table
from charles.database.orm.tables.session import session_transcript_table
from charles.database.orm.tables.session import session_usage_daily_table
from charles.database.orm.tables.task import task_table
from charles.modules.sessions.domain.model import SHOWN_ORIGINS
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import IngestCursor
from charles.modules.sessions.domain.model import Source
from charles.modules.sessions.domain.model import Trigger

S = agent_session_table.c
T = session_transcript_table.c
C = session_transcript_chunk_table.c
D = session_usage_daily_table.c
TOP = 10
UNKNOWN_PROJECT = "(unknown)"
UNKNOWN_MODEL = "(unknown)"
# Where Charles puts a run's worktree inside its repository.
WORKTREES_MARK = "/.charles/worktrees/"
INBOX_STATUSES = ("waiting", "idle", "running")

# A session is internal when Charles started it: its origin says so or a task run is linked to it.
# Internal runs are automatic when a schedule started them; external ones when their CLI ran headless
# (the same rules as ``AgentSession.classify``, in SQL for the filters).
_TASK = task_table.c
# Not correlated: SQLite reads the runs' session ids once, where an EXISTS per session re-reads every run (and its
# prompt) for each one.
_HAS_TASK = S.id.in_(select(_TASK.session_id).where(_TASK.session_id.is_not(None)))
_SCHEDULED = exists().where(_TASK.session_id == S.id, _TASK.schedule_id.is_not(None))
_INTERNAL = or_(S.origin == "charles", _HAS_TASK)
_AUTOMATIC = or_(_SCHEDULED, and_(not_(_INTERNAL), S.headless.is_(True)))
# The console shows only the sessions Charles started: its runs and those of ``charles run``. The others are still
# read (a later ``charles run`` may resume one) but never listed, counted or opened.
_VISIBLE = or_(S.origin.in_(SHOWN_ORIGINS), _HAS_TASK)


@dataclass(frozen=True)
class SessionListing:
    """A session with what its task runs say about it: who triggered it, where from, which schedule."""

    session: AgentSession
    trigger: Trigger
    source: Source
    schedule_id: int | None


@dataclass(frozen=True)
class SessionFilters:
    """Filters of the sessions list (every one optional) and its page."""

    online: bool | None = None
    cli: str | None = None
    status: str | None = None
    project: str | None = None
    trigger: Trigger | None = None
    source: Source | None = None
    limit: int = 50
    offset: int = 0


@dataclass(frozen=True)
class UsageTotals:
    """Usage summed over a grouping ``key``."""

    key: str
    sessions: int
    requests: int
    turns: int
    tokens_in: int
    tokens_out: int
    cache_read: int
    cache_write: int
    cost: float


@dataclass(frozen=True)
class DayTotals(UsageTotals):
    """Usage on one local day (``key`` is its ISO date)."""

    day: date


@dataclass(frozen=True)
class TopSession:
    """A session ranked by context re-read (cache read) in the period; ``share`` of the period's total."""

    id: int
    cli: str
    title: str | None
    project_dir: str | None
    turns: int
    requests: int
    cache_read: int
    share: float
    seconds: float | None
    """First to last activity; None until both are known."""


@dataclass(frozen=True)
class InsightsReport:
    """Usage from ``start`` to ``end`` (``days`` local days): totals, per day, per project and CLI, top sessions.

    ``online`` is the sessions online now, whatever the period.
    """

    start: date
    end: date
    days: int
    totals: UsageTotals
    previous: UsageTotals
    online: int
    daily: list[DayTotals]
    by_project: list[UsageTotals]
    by_cli: list[UsageTotals]
    by_model: list[UsageTotals]
    top_sessions: list[TopSession]


# --------------------------------------------------------------------------------------------- sessions


def task_links(session: Session, session_ids: Iterable[int]) -> dict[int, int | None]:
    """Sessions with a linked task, mapped to the schedule that started it (``None`` when none did)."""
    links: dict[int, int | None] = {}
    ids = list(session_ids)
    if not ids:
        return links
    for session_id, schedule_id in session.execute(
        select(_TASK.session_id, _TASK.schedule_id).where(_TASK.session_id.in_(ids))
    ):
        sid = cast("int", session_id)  # never None: filtered by ``in_``
        links[sid] = links.get(sid) or schedule_id
    return links


def _listings(session: Session, rows: Sequence[AgentSession]) -> list[SessionListing]:
    links = task_links(session, (cast("int", r.id) for r in rows))
    listings = []
    for row in rows:
        schedule_id = links.get(cast("int", row.id))
        trigger, source = row.classify(linked=row.id in links, scheduled=schedule_id is not None)
        listings.append(SessionListing(row, trigger, source, schedule_id))
    return listings


def _in_repo(repo: str) -> ColumnElement[bool]:
    """Sessions that worked in ``repo``: in the folder itself or in one of Charles' run worktrees inside it.

    Exact, not a substring: ``/x/charles`` must not match ``/x/charles-web``. ``repo`` may end with a slash.
    """
    repo = repo.rstrip("/") or "/"
    return or_(S.project_dir == repo, S.project_dir.startswith(repo + WORKTREES_MARK, autoescape=True))


def _is(condition: ColumnElement[bool], *, want: bool) -> ColumnElement[bool]:
    return condition if want else not_(condition)


def list_sessions(session: Session, filters: SessionFilters) -> tuple[list[SessionListing], int]:
    """A page of sessions (online first, then most recently active) and how many match in all."""
    query = select(AgentSession).where(_VISIBLE)
    if filters.online is not None:
        query = query.where(S.online.is_(filters.online))
    if filters.cli:
        query = query.where(S.cli == filters.cli)
    if filters.status:
        query = query.where(S.status == filters.status)
    if filters.project:
        query = query.where(_in_repo(filters.project))
    if filters.trigger:
        query = query.where(_is(_AUTOMATIC, want=filters.trigger == "automatic"))
    if filters.source:
        query = query.where(_is(_INTERNAL, want=filters.source == "internal"))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(
        query.order_by(S.online.desc(), S.last_event_at.desc().nulls_last()).limit(filters.limit).offset(filters.offset)
    ).all()
    return _listings(session, rows), total


def models_seen(session: Session, cli: str) -> list[str]:
    """The distinct models the sessions of an agent CLI ran with."""
    table = agent_session_table
    query = select(table.c.model).where(table.c.cli == cli, table.c.model.is_not(None)).distinct()
    return [model for model in session.scalars(query) if model]


def find_session(session: Session, session_id: int) -> AgentSession | None:
    """The session with this id, or ``None``."""
    return session.get(AgentSession, session_id)


def run_session(session: Session, run_id: int, pid: int) -> AgentSession | None:
    """The agent session of a run: the one linked to it, else the online one whose CLI runs as ``pid``.

    The pid finds the sessions Charles learns no id for (opencode), and those not linked yet.
    """
    linked = session.execute(select(_TASK.session_id).where(_TASK.id == run_id)).scalar_one_or_none()
    if linked is not None:
        return session.get(AgentSession, linked)
    return session.scalars(select(AgentSession).where(S.pid == pid, S.online.is_(True)).limit(1)).first()


def get_session(session: Session, session_id: int) -> SessionListing | None:
    """One session the console shows, with its task links, or ``None``."""
    row = session.scalars(select(AgentSession).where(S.id == session_id, _VISIBLE)).first()
    return None if row is None else _listings(session, [row])[0]


def inbox_sessions(session: Session) -> list[SessionListing]:
    """Online sessions that are waiting, idle or running: waiting first, then most recently active."""
    rows = session.scalars(
        select(AgentSession)
        .where(S.online.is_(True), S.status.in_(INBOX_STATUSES), _VISIBLE)
        .order_by(S.status.desc(), S.last_event_at.desc())
    ).all()
    return _listings(session, rows)


def get_cursor(session: Session, source: str, key: str) -> IngestCursor:
    """How far ``(source, key)`` has been read; a cursor at the start (not stored) when never read."""
    return session.get(IngestCursor, (source, key)) or IngestCursor(source=source, key=key)


def moved(session: Session, cli: str, external_id: str, path: str) -> bool:
    """The session was last read from another file than ``path``: its CLI moved the transcript to another folder.

    What Charles holds of the session (usage, archive) came from that file, and a cursor is per file: the one of
    ``path`` (none, or an old one when the transcript moved back) does not say what is already counted.
    """
    known = session.scalar(select(S.source_path).where(S.cli == cli, S.external_id == external_id))
    return known is not None and known != path


@dataclass(frozen=True)
class ArchivedTranscript:
    """What the archive holds of a session: how far it reaches, its size raw and stored, and its chunks in order."""

    version: int
    raw_bytes: int
    stored_bytes: int
    chunks: list[bytes]


def archived_versions(session: Session, cli: str) -> dict[str, int]:
    """How far the archive of each session of ``cli`` reaches, by the session's id in its CLI."""
    query = select(S.external_id, T.version).join(session_transcript_table, T.session_id == S.id)
    rows = session.execute(query.where(S.cli == cli))
    return {r.external_id: r.version for r in rows}


@dataclass(frozen=True)
class Unarchived:
    """A session whose source has bytes Charles read before it archived them: ``0`` to ``until``."""

    session_id: int
    cli: str
    source_path: str
    until: int


def unarchived(session: Session, clis: Iterable[str], expired_before: datetime | None = None) -> list[Unarchived]:
    """Sessions of ``clis`` read from a file whose archive does not start at its first byte.

    ``until``: where the archive starts, or (nothing archived) how far the file was read. Oldest sessions first.
    Those the retention would drop (hidden, quiet since ``expired_before``) are left out.
    """
    expired = and_(not_(_VISIBLE), S.last_event_at < expired_before) if expired_before is not None else false()
    first = select(C.session_id, func.min(C.start_offset).label("start")).group_by(C.session_id).subquery()
    rows = session.execute(
        select(S.id, S.cli, S.external_id, S.source_path, first.c.start)
        .outerjoin(first, first.c.session_id == S.id)
        .where(S.cli.in_(list(clis)), S.source_path.is_not(None), or_(first.c.start.is_(None), first.c.start > 0))
        .where(not_(expired))
        .order_by(S.id)
    ).all()
    found = []
    for r in rows:
        until = r.start
        if until is None:  # the cursor of claude's and pi's files is their path; codex's its session id
            until = get_cursor(session, r.cli, r.external_id if r.cli == "codex" else r.source_path).offset
        if until > 0:
            found.append(Unarchived(r.id, r.cli, r.source_path, until))
    return found


def compactable(session: Session, quiet_before: datetime, min_chunks: int, limit: int) -> list[int]:
    """Sessions quiet since ``quiet_before`` whose archive has more than ``min_chunks`` chunks."""
    many = select(C.session_id).group_by(C.session_id).having(func.count() > min_chunks)
    query = (
        select(S.id)
        .where(S.id.in_(many), S.online.is_(False), or_(S.last_event_at.is_(None), S.last_event_at < quiet_before))
        .order_by(S.id)
        .limit(limit)
    )
    return list(session.scalars(query))


def chunks(session: Session, session_id: int) -> list[tuple[int, int, int, bytes]]:
    """The session's archived chunks as ``(start, end, raw bytes, data)``, in order."""
    query = select(C.start_offset, C.end_offset, C.raw_bytes, C.data).where(C.session_id == session_id)
    return [(r[0], r[1], r[2], r[3]) for r in session.execute(query.order_by(C.start_offset))]


def expired_sessions(session: Session, cli: str, before: datetime) -> set[str]:
    """The sessions of ``cli`` (their id in the CLI) the retention drops: not shown, and quiet since ``before``."""
    query = select(S.external_id).where(S.cli == cli, not_(_VISIBLE), S.last_event_at < before)
    return set(session.scalars(query))


def expired_transcripts(session: Session, before: datetime) -> list[int]:
    """Sessions the console does not show, quiet since ``before``, that still have an archived transcript."""
    query = select(S.id).join(session_transcript_table, T.session_id == S.id)
    return list(session.scalars(query.where(not_(_VISIBLE), S.last_event_at < before).order_by(S.id)))


def transcript_stamp(session: Session, session_id: int) -> tuple[int, int] | None:
    """How far the session's archive reaches and its raw size: it changes whenever the archive does."""
    row = session.execute(select(T.version, T.raw_bytes).where(T.session_id == session_id)).first()
    return None if row is None else (row.version, row.raw_bytes)


def transcript_head(session: Session, session_id: int) -> bytes | None:
    """The session's first archived chunk, still compressed; ``None`` when nothing is archived."""
    query = select(C.data).where(C.session_id == session_id).order_by(C.start_offset).limit(1)
    return session.scalars(query).first()


def transcript(session: Session, session_id: int) -> ArchivedTranscript | None:
    """The session's archived transcript, compressed chunk by chunk; ``None`` when nothing is archived."""
    header = session.execute(select(T.version, T.raw_bytes, T.stored_bytes).where(T.session_id == session_id)).first()
    if header is None:
        return None
    chunks = session.scalars(select(C.data).where(C.session_id == session_id).order_by(C.start_offset))
    return ArchivedTranscript(header.version, header.raw_bytes, header.stored_bytes, list(chunks))


# --------------------------------------------------------------------------------------------- insights


def _sums() -> list[ColumnElement[Any]]:
    return [
        func.count(func.distinct(D.session_id)).label("sessions"),
        func.sum(D.requests).label("requests"),
        func.sum(D.turns).label("turns"),
        func.sum(D.tokens_in).label("tokens_in"),
        func.sum(D.tokens_out).label("tokens_out"),
        func.sum(D.cache_read).label("cache_read"),
        func.sum(D.cache_write).label("cache_write"),
        func.sum(D.cost).label("cost"),
    ]


def _counts(r: Any) -> dict[str, Any]:  # ruff: ignore[any-type]
    return {
        **{
            f: (getattr(r, f) or 0)
            for f in ("sessions", "requests", "turns", "tokens_in", "tokens_out", "cache_read", "cache_write")
        },
        "cost": float(r.cost or 0.0),
    }


def _totals(key: str, r: Any) -> UsageTotals:  # ruff: ignore[any-type]
    return UsageTotals(key=key, **_counts(r))


def _span(start: datetime | None, end: datetime | None) -> float | None:
    """Seconds from ``start`` to ``end``; None when either is unknown."""
    return None if start is None or end is None else (end - start).total_seconds()


def _repo_of(project_dir: str | None) -> str:
    """The repository a session worked in: a run's worktree (``<repo>/.charles/worktrees/run-N``) counts as its repo."""
    return project_dir.split(WORKTREES_MARK, 1)[0] if project_dir else UNKNOWN_PROJECT


def _merged(rows: Sequence[Any], key: Callable[[Any], str | None], top: int | None = TOP) -> list[UsageTotals]:
    """Rows summed per ``key`` (sessions are distinct per row, so they add up), most expensive first, the ``top``.

    A row whose ``key`` is ``None`` is left out.
    """
    merged: dict[str, dict[str, Any]] = {}
    for r in rows:
        group = key(r)
        if group is None:
            continue
        counts = _counts(r)
        into = merged.setdefault(group, dict.fromkeys(counts, 0))
        for field, value in counts.items():
            into[field] += value
    ranked = sorted(merged.items(), key=lambda kv: (-kv[1]["cost"], -kv[1]["requests"], kv[0]))
    return [UsageTotals(key=k, **{**v, "cost": float(v["cost"])}) for k, v in ranked[:top]]


def _usage_since(since: date, until: date | None = None) -> Select[Any]:
    """Usage of the sessions the console shows, summed, from the local day ``since`` to ``until`` (included)."""
    base = select(*_sums()).select_from(session_usage_daily_table).join(agent_session_table, S.id == D.session_id)
    usage = base.where(_VISIBLE, D.day >= since)
    return usage if until is None else usage.where(D.day <= until)


def _by_repo(
    session: Session, usage: Select[Any], top: int | None = TOP, project_of: Callable[[str], str | None] | None = None
) -> list[UsageTotals]:
    """``usage`` per repository (a run's worktree counts as its repo): the per-project figures of insights.

    ``project_of`` maps a repository to the project it counts for, ``None`` to leave it out.
    """
    rows = session.execute(usage.add_columns(S.project_dir).group_by(S.project_dir)).all()
    if project_of is None:
        return _merged(rows, lambda r: _repo_of(r.project_dir), top)
    return _merged(rows, lambda r: project_of(_repo_of(r.project_dir)) if r.project_dir else None, top)


@dataclass(frozen=True)
class RepoActivity:
    """The sessions of one repository: how many, online, asking for you, when last active, their cost in the period."""

    path: str
    sessions: int
    running: int
    needs_you: int
    last_activity: datetime | None
    cost: float


def repo_activity(session: Session, days: int) -> list[RepoActivity]:
    """Each repository the console's sessions worked in, a run's worktree counting as its repo.

    ``cost`` covers the last ``days`` local days, as insights' per-project cost; the rest covers every session.
    Sessions with no folder have no repository and are left out.
    """
    online = S.online.is_(True)
    rows = session.execute(
        select(
            S.project_dir,
            func.count().label("sessions"),
            func.count().filter(online).label("running"),
            func.count().filter(online, S.status == "waiting").label("needs_you"),
            func.max(S.last_event_at).label("last_activity"),
        )
        .where(_VISIBLE)
        .group_by(S.project_dir)
    ).all()
    since = date.today() - timedelta(days=days - 1)  # ruff: ignore[call-date-today] - local days, as insights
    cost = {u.key: u.cost for u in _by_repo(session, _usage_since(since), top=None)}
    merged: dict[str, dict[str, Any]] = {}
    for r in rows:
        if not r.project_dir:
            continue
        into = merged.setdefault(
            _repo_of(r.project_dir), {"sessions": 0, "running": 0, "needs_you": 0, "last_activity": None}
        )
        into["sessions"] += r.sessions
        into["running"] += r.running
        into["needs_you"] += r.needs_you
        last = r.last_activity
        if last is not None and (into["last_activity"] is None or last > into["last_activity"]):
            into["last_activity"] = last
    return [RepoActivity(path=k, **v, cost=cost.get(k, 0.0)) for k, v in sorted(merged.items())]


def insights(
    session: Session, start: date, end: date, project_of: Callable[[str], str | None] | None = None
) -> InsightsReport:
    """Usage from the local day ``start`` to ``end`` (both included), and as many days before for comparison.

    ``project_of`` maps a session's repository to the project its cost counts for, ``None`` to leave it out of the
    per-project figures; by default each repository is its own project.
    """
    days = (end - start).days + 1
    daily_table = session_usage_daily_table
    joined = _usage_since(start, end)
    totals = session.execute(joined).one()
    previous = session.execute(_usage_since(start - timedelta(days=days), start - timedelta(days=1))).one()
    daily = session.execute(joined.add_columns(D.day).group_by(D.day).order_by(D.day)).all()
    by_cli = session.execute(joined.add_columns(S.cli).group_by(S.cli)).all()
    by_model = session.execute(joined.add_columns(S.model).group_by(S.model)).all()
    top = session.execute(
        select(
            S.id,
            S.cli,
            S.title,
            S.project_dir,
            S.started_at,
            S.last_event_at,
            func.sum(D.turns).label("turns"),
            func.sum(D.requests).label("requests"),
            func.sum(D.cache_read).label("cache_read"),
        )
        .join(daily_table, D.session_id == S.id)
        .where(D.day >= start, D.day <= end, _VISIBLE)
        .group_by(S.id)
        .order_by(func.sum(D.cache_read).desc())
        .limit(TOP)
    ).all()
    online = session.scalar(select(func.count()).where(S.online.is_(True), _VISIBLE)) or 0

    total_read = int(totals.cache_read or 0)
    return InsightsReport(
        start=start,
        end=end,
        days=days,
        totals=_totals("total", totals),
        previous=_totals("previous", previous),
        online=online,
        daily=[DayTotals(key=r.day.isoformat(), day=r.day, **_counts(r)) for r in daily],
        by_project=_by_repo(session, joined, project_of=project_of),
        by_cli=_merged(by_cli, lambda r: r.cli),
        by_model=_merged(by_model, lambda r: r.model or UNKNOWN_MODEL),
        top_sessions=[
            TopSession(
                id=r.id,
                cli=r.cli,
                title=r.title,
                project_dir=r.project_dir,
                turns=r.turns or 0,
                requests=r.requests or 0,
                cache_read=r.cache_read or 0,
                share=(r.cache_read or 0) / total_read if total_read else 0.0,
                seconds=_span(r.started_at, r.last_event_at),
            )
            for r in top
        ],
    )
