"""Prompts command handlers.

One prompt per item kind: taking a kind first frees it from the prompt that had it, before the aggregate
changes, so the unique ``use_for`` never holds twice within a flush. A refused edit rolls that back too.
"""

from charles.core.clock import now
from charles.core.registry import command_handler
from charles.modules.prompts.domain.commands import CreatePrompt
from charles.modules.prompts.domain.commands import DeletePrompt
from charles.modules.prompts.domain.commands import RestorePrompt
from charles.modules.prompts.domain.commands import UpdatePrompt
from charles.modules.prompts.domain.model import Prompt
from charles.modules.prompts.repository import PromptChecks
from charles.modules.prompts.service.unit_of_work import PromptsUnitOfWork


@command_handler(CreatePrompt)
def create_prompt(cmd: CreatePrompt, prompts_uow: PromptsUnitOfWork) -> int | None:
    """Create a prompt and return its id."""
    with prompts_uow:
        repository = prompts_uow.repository
        if use_for := cmd.use_for or None:
            repository.release_use_for(use_for, keep=None)
        prompt = Prompt.create(
            name=cmd.name,
            body=cmd.body,
            use_for=cmd.use_for,
            at=now(),
            lookups=PromptChecks(repository, cmd.item_kinds),
        )
        repository.add(prompt)
        prompts_uow.commit()
        return prompt.id


@command_handler(UpdatePrompt)
def update_prompt(cmd: UpdatePrompt, prompts_uow: PromptsUnitOfWork) -> None:
    """Replace a prompt; a new name or text makes a new version (see ``Prompt.update``)."""
    with prompts_uow:
        repository = prompts_uow.repository
        prompt = repository.get(cmd.prompt_id)
        use_for = cmd.use_for or None
        if use_for is not None and use_for != prompt.use_for:
            repository.release_use_for(use_for, keep=prompt.id)
        prompt.update(
            name=cmd.name,
            body=cmd.body,
            use_for=cmd.use_for,
            at=now(),
            lookups=PromptChecks(repository, cmd.item_kinds),
        )
        prompts_uow.commit()


@command_handler(RestorePrompt)
def restore_prompt(cmd: RestorePrompt, prompts_uow: PromptsUnitOfWork) -> None:
    """Bring back a version's name and text as a new version."""
    with prompts_uow:
        repository = prompts_uow.repository
        checks = PromptChecks(repository, cmd.item_kinds)
        repository.get(cmd.prompt_id).restore(cmd.version, at=now(), lookups=checks)
        prompts_uow.commit()


@command_handler(DeletePrompt)
def delete_prompt(cmd: DeletePrompt, prompts_uow: PromptsUnitOfWork) -> None:
    """Delete a prompt no agent uses (its revisions go with it)."""
    with prompts_uow:
        repository = prompts_uow.repository
        prompt = repository.get(cmd.prompt_id)
        prompt.delete(
            used_by=repository.used_by(cmd.prompt_id), included_by=repository.included_by(prompt.name, prompt.id)
        )
        repository.delete(prompt)
        prompts_uow.commit()
