"""Agents repository and views on the real schema."""

import pytest
from sqlalchemy import select

from charles.core import clock
from charles.core.exceptions import NotFoundError
from charles.integrations.agent_cli.rules import AGENT_CLI_RULES
from charles.modules.agents import views
from charles.modules.agents.domain.model import Agent
from charles.modules.agents.service.unit_of_work import AgentsUnitOfWork
from charles.modules.prompts.domain.model import Prompt
from charles.modules.prompts.service.unit_of_work import PromptsUnitOfWork
from charles.modules.schedules.domain.model import Schedule
from charles.modules.tasks.domain.model import Task


def make_prompt(database, name: str = "Mine", body: str = "Do the work") -> int:
    uow = PromptsUnitOfWork(database.session_factory)
    with uow:
        prompt = Prompt.create(
            name=name,
            body=body,
            use_for=None,
            at=clock.now(),
            lookups=uow.repository,
        )
        uow.repository.add(prompt)
        uow.commit()
    assert prompt.id is not None
    return prompt.id


def create(uow: AgentsUnitOfWork, name: str, prompt_id: int) -> int:
    with uow:
        agent = Agent.create(
            name=name,
            cli="claude",
            prompt_id=prompt_id,
            model="opus",
            effort=None,
            allowed_tools=["Bash(git:*)"],
            at=clock.now(),
            lookups=uow.repository,
            rules=AGENT_CLI_RULES,
        )
        uow.repository.add(agent)
        uow.commit()
    assert agent.id is not None
    return agent.id


def test_store_load_update_and_list(database):
    prompt_id = make_prompt(database)
    uow = AgentsUnitOfWork(database.session_factory)
    agent_id = create(uow, "Zed", prompt_id)
    create(uow, "Alpha", prompt_id)
    with uow:
        agent = uow.repository.get(agent_id)
        assert agent.events == []  # reset on load
        assert (agent.model, agent.allowed_tools) == ("opus", ["Bash(git:*)"])
        assert [a.name for a in uow.repository.get_all()] == ["Alpha", "Zed"]
        agent.update(
            name="Zed",
            cli="pi",
            prompt_id=prompt_id,
            model=None,
            effort="off",
            allowed_tools=[],
            at=clock.now(),
            lookups=uow.repository,
            rules=AGENT_CLI_RULES,
        )
        uow.commit()
    with database.session() as session:
        stored = views.get_agent(session, agent_id)
        assert (stored.cli, stored.effort, stored.allowed_tools) == ("pi", "off", [])
        assert [a.name for a in views.list_agents(session)] == ["Alpha", "Zed"]
        with pytest.raises(NotFoundError, match="Agent not found"):
            views.get_agent(session, 999)
    with uow, pytest.raises(NotFoundError, match="Agent not found"):
        uow.repository.get(999)


def test_lookups(database):
    prompt_id = make_prompt(database)
    uow = AgentsUnitOfWork(database.session_factory)
    agent_id = create(uow, "Triage", prompt_id)
    with uow:
        assert uow.repository.prompt_exists(prompt_id)
        assert not uow.repository.prompt_exists(999)
        assert uow.repository.name_taken("Triage", None)
        assert uow.repository.name_taken("Triage", agent_id + 1)
        assert not uow.repository.name_taken("Triage", agent_id)
        assert not uow.repository.name_taken("Other", None)


def test_delete_takes_its_schedules_and_unlinks_its_runs(database):
    prompt_id = make_prompt(database)
    uow = AgentsUnitOfWork(database.session_factory)
    agent_id = create(uow, "Triage", prompt_id)
    now = clock.now()
    with database.session() as db:
        db.add(Schedule(agent_id=agent_id, every_minutes=60, created_at=now, updated_at=now))
        db.add(Task(title="t", prompt="p", project_dir="/w", agent_id=agent_id, created_at=now, updated_at=now))
    with uow:
        agent = uow.repository.get(agent_id)
        agent.delete()
        uow.repository.delete(agent)
        uow.commit()
    with database.session() as db:
        assert db.scalar(select(Schedule.id).where(Schedule.agent_id == agent_id)) is None
        assert list(db.scalars(select(Task.agent_id))) == [None]
