"""Schedules repository and views on SQLite."""

from datetime import timedelta

import pytest

from charles.app.schedules import agent_run
from charles.core import clock
from charles.core.exceptions import NotFoundError
from charles.modules.agents.domain.model import Agent
from charles.modules.prompts.domain.model import Prompt
from charles.modules.schedules import views
from charles.modules.schedules.domain.model import Schedule
from charles.modules.schedules.repository import ScheduleRepository
from charles.modules.tasks import views as task_views
from charles.modules.tasks.domain.model import Task
from tests.modules.agents.test_repository import make_prompt


def add_agent(database, name: str, **kw) -> int:
    prompt_id = make_prompt(database, name=f"{name} prompt", body=f"{name} body")
    now = clock.now()
    with database.session() as db:
        agent = Agent(name=name, cli="pi", prompt_id=prompt_id, created_at=now, updated_at=now, **kw)
        db.add(agent)
        db.flush()
        return agent.id


def add_schedule(database, agent_id: int, **kw) -> int:
    now = clock.now()
    with database.session() as db:
        schedule = Schedule(**({"agent_id": agent_id, "every_minutes": 60, "created_at": now, "updated_at": now} | kw))
        db.add(schedule)
        db.flush()
        return schedule.id


def add_run(database, schedule_id: int, status: str) -> int:
    now = clock.now()
    with database.session() as db:
        task = Task(
            title="t",
            prompt="p",
            project_dir="/w",
            status=status,
            schedule_id=schedule_id,
            created_at=now,
            updated_at=now,
        )
        db.add(task)
        db.flush()
        return task.id


def test_list_is_by_agent_name_then_creation(database):
    zed, abe = add_agent(database, "Zed"), add_agent(database, "Abe")
    first, second, third = add_schedule(database, zed), add_schedule(database, abe), add_schedule(database, abe)
    with database.session() as db:
        assert [s.id for s in views.list_schedules(db)] == [second, third, first]
        assert views.get_schedule(db, first).agent_id == zed
        with pytest.raises(NotFoundError, match="Schedule not found"):
            views.get_schedule(db, 999)


def test_runs_last_run_and_busy(database):
    schedule_id = add_schedule(database, add_agent(database, "Triage"))
    with database.session() as db:
        last, counts = (
            task_views.last_run_of_schedule(db, schedule_id),
            task_views.run_counts_of_schedule(db, schedule_id),
        )
        assert (last, counts) == (None, (0, 0))
        assert task_views.busy_schedules(db) == frozenset()
    add_run(database, schedule_id, "failed")
    last = add_run(database, schedule_id, "running")
    with database.session() as db:
        assert task_views.last_run_of_schedule(db, schedule_id).id == last
        assert task_views.run_counts_of_schedule(db, schedule_id) == (2, 1)
        assert task_views.busy_schedules(db) == {schedule_id}


def test_repository_and_views_load_due_schedules(database):
    agent_id = add_agent(database, "Triage", model="m", allowed_tools=["Read"])
    now = clock.now()
    due = add_schedule(database, agent_id, next_run_at=now - timedelta(minutes=1))
    add_schedule(database, agent_id, next_run_at=now - timedelta(minutes=1), enabled=False)
    add_schedule(database, agent_id, next_run_at=now + timedelta(minutes=1))
    with database.session() as db:
        repository = ScheduleRepository(db)
        assert [s.id for s in repository.due(now)] == [due]
        assert [s.id for s in views.due(db, now)] == [due]
        assert [s.id for s in repository.get_all()] == [due, due + 1, due + 2]
        assert repository.get(due).agent_id == agent_id
        with pytest.raises(NotFoundError, match="Schedule not found"):
            repository.get(999)


def test_what_a_run_of_an_agent_starts_from(database):
    agent_id = add_agent(database, "Triage", model="m", allowed_tools=["Read"])
    with database.session() as db:
        agent = agent_run(db, agent_id)
        assert (agent.name, agent.cli, agent.model, agent.allowed_tools, agent.prompt) == (
            "Triage",
            "pi",
            "m",
            ("Read",),
            "Triage body",
        )
        assert agent.prompt_version == 1
        assert agent_run(db, 999) is None


def test_an_agent_run_gets_its_prompt_with_the_includes_expanded(database, caplog):
    agent_id = add_agent(database, "Triage")
    shared = make_prompt(database, name="Shell", body="zsh on macOS")
    with database.session() as db:
        agent = db.get(Agent, agent_id)
        prompt = db.get(Prompt, agent.prompt_id)
        prompt.body = "{{> Shell}}\nTriage."
    with database.session() as db:
        assert agent_run(db, agent_id).prompt == "zsh on macOS\nTriage."
        db.get(Prompt, shared).name = "Renamed outside Charles"
    with database.session() as db:
        assert agent_run(db, agent_id) is None  # cannot expand: skipped, and said why
    assert "cannot be expanded" in caplog.text


def test_delete_unlinks_its_runs(database):
    schedule_id = add_schedule(database, add_agent(database, "Triage"))
    run_id = add_run(database, schedule_id, "done")
    with database.session() as db:
        repository = ScheduleRepository(db)
        repository.delete(repository.get(schedule_id))
    with database.session() as db:
        assert db.get(Task, run_id).schedule_id is None
