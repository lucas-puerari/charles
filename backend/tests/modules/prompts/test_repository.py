"""Prompts repository and views on the real schema."""

import pytest
from sqlalchemy import func
from sqlalchemy import select

from charles.core import clock
from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.prompt import prompt_revision_table
from charles.modules.agents.domain.model import Agent
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.prompts import views
from charles.modules.prompts.domain.model import Prompt
from charles.modules.prompts.repository import PromptChecks
from charles.modules.prompts.service.unit_of_work import PromptsUnitOfWork
from charles.modules.providers.domain.catalog import ITEM_KINDS
from charles.modules.providers.domain.model import Provider


def create(uow: PromptsUnitOfWork, name: str, *, use_for: str | None = None) -> int:
    with uow:
        prompt = Prompt.create(
            name=name,
            body="Fix {{url}}",
            use_for=use_for,
            at=clock.now(),
            lookups=PromptChecks(uow.repository, frozenset(ITEM_KINDS)),
        )
        uow.repository.add(prompt)
        uow.commit()
    assert prompt.id is not None
    return prompt.id


def test_store_load_and_delete_with_revisions(database):
    uow = PromptsUnitOfWork(database.session_factory)
    prompt_id = create(uow, "Mine")
    with uow:
        prompt = uow.repository.get(prompt_id)
        assert prompt.events == []  # reset on load
        assert prompt.name in [p.name for p in uow.repository.get_all()]
        prompt.update(
            name="Mine",
            body="Two",
            use_for=None,
            at=clock.now(),
            lookups=uow.repository,
        )
        uow.commit()
    with database.session() as session:
        assert [(r.version, r.body) for r in views.revisions(session, prompt_id)] == [(2, "Two"), (1, "Fix {{url}}")]
        assert views.get_prompt(session, prompt_id).version == 2
        assert "Mine" in [p.name for p in views.list_prompts(session)]
        with pytest.raises(NotFoundError, match="Prompt not found"):
            views.revisions(session, 999)
    with uow:
        with pytest.raises(NotFoundError, match="Prompt not found"):
            uow.repository.get(999)
        uow.repository.delete(uow.repository.get(prompt_id))
        uow.commit()
    with database.session() as session:
        count = select(func.count()).where(prompt_revision_table.c.prompt_id == prompt_id)
        assert session.scalar(count) == 0  # gone with their prompt (ON DELETE CASCADE)


def test_release_use_for_and_name_taken(database):
    uow = PromptsUnitOfWork(database.session_factory)
    with uow:
        seeded = next(p for p in uow.repository.get_all() if p.use_for == "checks_failed")
        assert uow.repository.name_taken(seeded.name, None)
        assert not uow.repository.name_taken(seeded.name, seeded.id)
        uow.repository.release_use_for("checks_failed", keep=seeded.id)
        assert seeded.use_for == "checks_failed"  # the one kept
        uow.repository.release_use_for("checks_failed", keep=None)
        assert seeded.use_for is None
        uow.commit()
    assert create(uow, "Fix CI my way", use_for="checks_failed")


def test_used_by_and_attribution(database):
    uow = PromptsUnitOfWork(database.session_factory)
    prompt_id = create(uow, "Mine")
    now = clock.now()
    with database.session() as db:
        for name in ("Zed", "Alpha"):
            db.add(Agent(name=name, cli="claude", prompt_id=prompt_id, created_at=now, updated_at=now))
        db.flush()
        agent_id = db.scalar(select(Agent.id).where(Agent.name == "Zed"))
        provider = Provider(kind="gitlab", config={}, status={}, enabled=True, poll_seconds=60, created_at=now)
        db.add(provider)
        db.flush()
        item = AttentionItem(
            provider_id=provider.id,
            source="gitlab",
            kind="checks_failed",
            fingerprint="f",
            title="t",
            url="https://example.org",
            state="open",
            payload={},
            first_seen_at=now,
            updated_at=now,
        )
        db.add(item)
        db.flush()
        item_id = item.id
    with uow:
        assert uow.repository.used_by(prompt_id) == ["Alpha", "Zed"]
    with database.session() as session:
        assert views.used_by(session, prompt_id) == ["Alpha", "Zed"]
        assert views.attribution(session, agent_id=agent_id, source_item_id=item_id) == (prompt_id, 1)
        seeded = next(p for p in views.list_prompts(session) if p.use_for == "checks_failed")
        assert views.attribution(session, agent_id=None, source_item_id=item_id) == (seeded.id, seeded.version)
        assert views.attribution(session, agent_id=None, source_item_id=None) == (None, None)
        assert views.attribution(session, agent_id=999, source_item_id=None) == (None, None)


def test_includes_on_the_real_schema(database):
    uow = PromptsUnitOfWork(database.session_factory)
    with uow:
        checks = PromptChecks(uow.repository, frozenset(ITEM_KINDS))
        for name, body in (("Shell", "zsh on macOS"), ("Reviewer", "{{> Shell}}\nReview."), ("Other", "{{>Shell}}")):
            uow.repository.add(Prompt.create(name=name, body=body, use_for=None, at=clock.now(), lookups=checks))
        uow.commit()
    with database.session() as session:
        assert views.body_of(session, "Shell") == "zsh on macOS"
        assert views.body_of(session, "Nope") is None
        assert views.included_by(session, "Shell", None) == ["Other", "Reviewer"]
        reviewer = next(p for p in views.list_prompts(session) if p.name == "Reviewer")
        assert views.included_by(session, "Shell", reviewer.id) == ["Other"]
        assert views.expand_includes(session, "{{> Reviewer}}") == "zsh on macOS\nReview."
