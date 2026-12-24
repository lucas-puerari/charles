"""Prompts read side: prompts, the agents using them, their revisions, and the prompt a run starts from."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from charles.core.exceptions import NotFoundError
from charles.database.orm.tables.agent import agent_table
from charles.database.orm.tables.inbox import attention_item_table
from charles.database.orm.tables.prompt import prompt_revision_table
from charles.database.orm.tables.prompt import prompt_table
from charles.modules.prompts.domain.includes import expand
from charles.modules.prompts.domain.includes import included
from charles.modules.prompts.domain.model import Prompt
from charles.modules.prompts.domain.model import PromptRevision


def list_prompts(session: Session) -> list[Prompt]:
    """All prompts, by name."""
    return list(session.scalars(select(Prompt).order_by(prompt_table.c.name)))


def used_by(session: Session, prompt_id: int) -> list[str]:
    """Names of the agents that use the prompt, sorted."""
    return list(
        session.scalars(
            select(agent_table.c.name).where(agent_table.c.prompt_id == prompt_id).order_by(agent_table.c.name)
        )
    )


def body_of(session: Session, name: str) -> str | None:
    """The text of the prompt called ``name``, if any."""
    body: str | None = session.scalar(select(prompt_table.c.body).where(prompt_table.c.name == name))
    return body


def included_by(session: Session, name: str, prompt_id: int | None) -> list[str]:
    """Names of the prompts other than ``prompt_id`` that include ``name`` (``{{> name}}``), sorted."""
    query = select(prompt_table.c.name, prompt_table.c.body).where(
        prompt_table.c.body.contains("{{>"), prompt_table.c.id != prompt_id
    )
    return sorted(row.name for row in session.execute(query) if name in included(row.body))


def expand_includes(session: Session, text: str) -> str:
    """``text`` with every ``{{> Name}}`` replaced by that prompt's text, nested includes too.

    An include that does not expand is a ``DomainValidationError`` (``includes.expand``).
    """
    return expand(text, lambda name: body_of(session, name))


def get_prompt(session: Session, prompt_id: int) -> Prompt:
    """A prompt by id.

    Raises:
        NotFoundError: No such prompt.
    """
    prompt = session.get(Prompt, prompt_id)
    if prompt is None:
        raise NotFoundError("Prompt not found")
    return prompt


def revisions(session: Session, prompt_id: int) -> list[PromptRevision]:
    """The versions of a prompt, newest first (``NotFoundError`` for an unknown prompt)."""
    get_prompt(session, prompt_id)
    query = (
        select(PromptRevision)
        .where(prompt_revision_table.c.prompt_id == prompt_id)
        .order_by(prompt_revision_table.c.version.desc())
    )
    return list(session.scalars(query))


def attribution(session: Session, *, agent_id: int | None, source_item_id: int | None) -> tuple[int | None, int | None]:
    """The ``(prompt id, version)`` a run starts from: its agent's prompt, else the item kind's, else none."""
    query = select(prompt_table.c.id, prompt_table.c.version)
    if agent_id is not None:
        query = query.join(agent_table, agent_table.c.prompt_id == prompt_table.c.id).where(
            agent_table.c.id == agent_id
        )
    elif source_item_id is not None:
        items = attention_item_table.c
        query = query.join(attention_item_table, items.kind == prompt_table.c.use_for).where(items.id == source_item_id)
    else:
        return None, None
    row = session.execute(query).first()
    return (row[0], row[1]) if row else (None, None)
