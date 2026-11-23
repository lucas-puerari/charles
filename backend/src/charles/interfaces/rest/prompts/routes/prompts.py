"""Prompts routes: named prompts, for agents and for sessions started from inbox items.

An agent points to one; editing it changes every agent using it. A prompt with ``use_for`` gives
the instructions of sessions started from that kind of inbox item. Every edit of the name or text is
a version that can be restored.
"""

from fastapi import APIRouter
from fastapi import Response
from fastapi import status
from sqlalchemy.orm import Session

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.interfaces.rest.prompts.schemas.prompt import PromptIn
from charles.interfaces.rest.prompts.schemas.prompt import PromptOut
from charles.interfaces.rest.prompts.schemas.prompt import RevisionOut
from charles.modules.prompts import views
from charles.modules.prompts.domain.commands import CreatePrompt
from charles.modules.prompts.domain.commands import DeletePrompt
from charles.modules.prompts.domain.commands import RestorePrompt
from charles.modules.prompts.domain.commands import UpdatePrompt
from charles.modules.prompts.domain.model import Prompt
from charles.modules.providers.domain.catalog import ITEM_KINDS

router = APIRouter()


def _out(session: Session, prompt: Prompt) -> PromptOut:
    fields = {k: getattr(prompt, k) for k in PromptOut.model_fields if k not in {"used_by", "included_by"}}
    return PromptOut(
        **fields,
        used_by=views.used_by(session, fields["id"]),
        included_by=views.included_by(session, prompt.name, prompt.id),
    )


def _read(database: DatabaseDep, prompt_id: int) -> PromptOut:
    with database.session() as session:
        return _out(session, views.get_prompt(session, prompt_id))


@router.get("")
def list_prompts(database: DatabaseDep) -> list[PromptOut]:
    """All prompts, by name."""
    with database.session() as session:
        return [_out(session, p) for p in views.list_prompts(session)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_prompt(body: PromptIn, bus: MessageBusDep, database: DatabaseDep) -> PromptOut:
    """Create a prompt."""
    prompt_id = bus.handle(
        CreatePrompt(
            name=body.name,
            body=body.body,
            use_for=body.use_for,
            item_kinds=frozenset(ITEM_KINDS),
        )
    )
    return _read(database, prompt_id)


@router.get("/{prompt_id}")
def get_prompt(prompt_id: int, database: DatabaseDep) -> PromptOut:
    """One prompt with its current version."""
    return _read(database, prompt_id)


@router.put("/{prompt_id}")
def update_prompt(prompt_id: int, body: PromptIn, bus: MessageBusDep, database: DatabaseDep) -> PromptOut:
    """Replace a prompt; the agents using it get the new text from their next run."""
    bus.handle(
        UpdatePrompt(
            prompt_id=prompt_id,
            name=body.name,
            body=body.body,
            use_for=body.use_for,
            item_kinds=frozenset(ITEM_KINDS),
        )
    )
    return _read(database, prompt_id)


@router.get("/{prompt_id}/revisions")
def list_revisions(prompt_id: int, database: DatabaseDep) -> list[RevisionOut]:
    """The versions of a prompt, newest first."""
    with database.session() as session:
        return [RevisionOut.model_validate(r) for r in views.revisions(session, prompt_id)]


@router.post("/{prompt_id}/revisions/{version}/restore")
def restore_revision(prompt_id: int, version: int, bus: MessageBusDep, database: DatabaseDep) -> PromptOut:
    """Bring back a version's name and text as a new version."""
    bus.handle(RestorePrompt(prompt_id=prompt_id, version=version, item_kinds=frozenset(ITEM_KINDS)))
    return _read(database, prompt_id)


@router.delete("/{prompt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prompt(prompt_id: int, bus: MessageBusDep) -> Response:
    """Delete a prompt no agent uses."""
    bus.handle(DeletePrompt(prompt_id=prompt_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
