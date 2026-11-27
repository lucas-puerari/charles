"""Schedules command handlers, with an in-memory repository."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import NotFoundError
from charles.modules.schedules.domain.commands import CreateSchedule
from charles.modules.schedules.domain.commands import DeleteSchedule
from charles.modules.schedules.domain.commands import RunDueSchedules
from charles.modules.schedules.domain.commands import RunScheduleNow
from charles.modules.schedules.domain.commands import UpdateSchedule
from charles.modules.schedules.domain.events import ScheduleFired
from charles.modules.schedules.domain.model import AgentRun
from charles.modules.schedules.domain.model import Schedule
from charles.modules.schedules.service.handlers.command_handlers import create_schedule
from charles.modules.schedules.service.handlers.command_handlers import delete_schedule
from charles.modules.schedules.service.handlers.command_handlers import run_due_schedules
from charles.modules.schedules.service.handlers.command_handlers import run_schedule_now
from charles.modules.schedules.service.handlers.command_handlers import update_schedule
from tests.utils.fakes import FakeUnitOfWork

T0 = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)


class InMemorySchedules:
    """The repository's interface over a dict; ``add`` assigns the next id, like a flush."""

    def __init__(self) -> None:
        self.seen: dict[int, Schedule] = {}
        self.stored: dict[int, Schedule] = {}
        self.flushed = 0

    def add(self, schedule: Schedule) -> None:
        schedule.id = len(self.stored) + 1
        self.stored[schedule.id] = schedule
        self.seen[id(schedule)] = schedule

    def flush(self) -> None:
        self.flushed += 1

    def get(self, schedule_id: int) -> Schedule:
        if schedule_id not in self.stored:
            raise NotFoundError("Schedule not found")
        schedule = self.stored[schedule_id]
        self.seen[id(schedule)] = schedule
        return schedule

    def delete(self, schedule: Schedule) -> None:
        del self.stored[schedule.id]

    def due(self, at: datetime) -> list[Schedule]:
        due = [s for s in self.stored.values() if s.enabled and s.next_run_at is not None and s.next_run_at <= at]
        for s in due:
            self.seen[id(s)] = s
        return due


AGENT = AgentRun(
    agent_id=3,
    name="Triage",
    cli="pi",
    model=None,
    effort=None,
    allowed_tools=("Read",),
    prompt="Triage",
    prompt_id=1,
    prompt_version=1,
)


def due_at(at, *, busy=frozenset(), agents=None, folders=("/w",), **change) -> RunDueSchedules:
    return RunDueSchedules(
        at=at,
        busy=busy,
        agents={3: AGENT} if agents is None else agents,
        workspace_folders=folders,
        docs_page=None,
        **change,
    )


def make(repository: InMemorySchedules, **kw) -> Schedule:
    schedule = Schedule(**({"agent_id": 3, "every_minutes": 60, "created_at": T0, "updated_at": T0} | kw))
    repository.add(schedule)
    return schedule


class TestCrud:
    def test_create_returns_the_id_after_a_flush(self):
        repository = InMemorySchedules()
        uow = FakeUnitOfWork(repository)
        schedule_id = create_schedule(CreateSchedule(agent_id=3, agent_exists=True, every_minutes=30), uow)
        assert schedule_id == 1
        assert (repository.flushed, uow.committed) == (1, 1)
        assert repository.stored[1].every_minutes == 30

    def test_create_and_update_keep_the_active_hours(self):
        repository = InMemorySchedules()
        uow = FakeUnitOfWork(repository)
        window = {"active_from": "07:00", "active_to": "20:00", "weekdays_only": True}
        create_schedule(CreateSchedule(agent_id=3, agent_exists=True, every_minutes=30, **window), uow)
        schedule = repository.stored[1]
        assert (schedule.active_from, schedule.active_to, schedule.weekdays_only) == ("07:00", "20:00", True)
        update_schedule(UpdateSchedule(schedule_id=1, agent_id=3, agent_exists=True, every_minutes=30), uow)
        assert (schedule.active_from, schedule.active_to, schedule.weekdays_only) == (None, None, False)

    def test_create_refused_commits_nothing(self):
        repository = InMemorySchedules()
        uow = FakeUnitOfWork(repository)
        with pytest.raises(NotFoundError):
            create_schedule(CreateSchedule(agent_id=999, agent_exists=False, every_minutes=30), uow)
        with pytest.raises(DomainValidationError):
            create_schedule(CreateSchedule(agent_id=3, agent_exists=True), uow)
        assert (repository.stored, uow.committed) == ({}, 0)

    def test_update_replaces_the_definition(self):
        repository = InMemorySchedules()
        make(repository)
        uow = FakeUnitOfWork(repository)
        update_schedule(
            UpdateSchedule(schedule_id=1, agent_id=3, agent_exists=True, daily_at="02:00", enabled=False), uow
        )
        assert (repository.stored[1].daily_at, repository.stored[1].next_run_at) == ("02:00", None)
        assert uow.committed == 1
        with pytest.raises(NotFoundError, match="Schedule"):
            update_schedule(UpdateSchedule(schedule_id=2, agent_id=3, agent_exists=True, every_minutes=60), uow)

    def test_delete(self):
        repository = InMemorySchedules()
        make(repository)
        uow = FakeUnitOfWork(repository)
        delete_schedule(DeleteSchedule(schedule_id=1), uow)
        assert repository.stored == {}
        with pytest.raises(NotFoundError):
            delete_schedule(DeleteSchedule(schedule_id=1), uow)


class TestRunDue:
    def test_fires_due_schedules_moves_every_due_one_on_and_commits_once(self):
        repository = InMemorySchedules()
        due = make(repository, next_run_at=T0)
        busy = make(repository, next_run_at=T0)
        later = make(repository, next_run_at=T0 + timedelta(hours=2))
        uow = FakeUnitOfWork(repository)
        assert run_due_schedules(due_at(T0 + timedelta(minutes=5), busy=frozenset({busy.id})), uow) == 2
        assert (due.next_run_at, busy.next_run_at) == (T0 + timedelta(hours=1), T0 + timedelta(hours=1))
        assert later.next_run_at == T0 + timedelta(hours=2)
        assert uow.committed == 1
        [event] = uow.collect_new_events()
        assert isinstance(event, ScheduleFired)
        assert (event.schedule_id, event.title, event.allowed_tools) == (due.id, "Triage (scheduled)", ("Read",))

    def test_a_gone_agent_skips_the_time(self):
        repository = InMemorySchedules()
        schedule = make(repository, next_run_at=T0)
        uow = FakeUnitOfWork(repository)
        assert run_due_schedules(due_at(T0, agents={}), uow) == 1
        assert uow.collect_new_events() == []
        assert schedule.next_run_at == T0 + timedelta(hours=1)

    def test_nothing_changed_skips_the_time_and_moves_on(self):
        repository = InMemorySchedules()
        watched = make(repository, next_run_at=T0, change_command="glab api mrs", change_key="k", fired_at=T0)
        changed = make(repository, next_run_at=T0, change_command="glab api mrs", change_key="k", fired_at=T0)
        uow = FakeUnitOfWork(repository)
        at = T0 + timedelta(minutes=30)
        cmd = due_at(
            at, change_keys={watched.id: "k", changed.id: "k2"}, last_run_ok=frozenset({watched.id, changed.id})
        )
        assert run_due_schedules(cmd, uow) == 2
        [event] = uow.collect_new_events()
        assert event.schedule_id == changed.id
        assert (watched.skipped_at, watched.next_run_at) == (at, T0 + timedelta(hours=1))
        assert (changed.change_key, changed.fired_at, changed.next_run_at) == ("k2", at, T0 + timedelta(hours=1))
        update_schedule(
            UpdateSchedule(
                schedule_id=watched.id, agent_id=3, agent_exists=True, every_minutes=60, change_command="glab api x"
            ),
            uow,
        )
        assert (watched.change_command, watched.change_key) == ("glab api x", None)

    def test_runs_one_now_without_moving_its_time(self):
        repository = InMemorySchedules()
        schedule = make(repository, next_run_at=T0)
        uow = FakeUnitOfWork(repository)
        cmd = RunScheduleNow(
            schedule_id=schedule.id, busy=False, agent=AGENT, workspace_folders=("/w",), docs_page=None
        )
        run_schedule_now(cmd, uow)
        assert schedule.next_run_at == T0
        assert uow.committed == 1
        [event] = uow.collect_new_events()
        assert (event.schedule_id, event.title) == (schedule.id, "Triage (manual)")
