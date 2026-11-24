"""Inbox command handlers. Fast actions call the provider CLIs through each provider's adapter."""

from charles.core.clock import now
from charles.core.exceptions import NotFoundError
from charles.core.registry import command_handler
from charles.integrations import ratelimit
from charles.integrations import registry
from charles.integrations.adapter import ItemRef
from charles.modules.inbox.domain.commands import AskItemRedraft
from charles.modules.inbox.domain.commands import DismissItem
from charles.modules.inbox.domain.commands import MarkItemsSeen
from charles.modules.inbox.domain.commands import ReconcileItems
from charles.modules.inbox.domain.commands import RunItemAction
from charles.modules.inbox.domain.commands import SaveItemDraft
from charles.modules.inbox.domain.commands import SnoozeItem
from charles.modules.inbox.domain.commands import UnsnoozeItem
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.inbox.domain.model import fingerprint
from charles.modules.inbox.domain.model import snooze_until
from charles.modules.inbox.service.unit_of_work import InboxUnitOfWork


def _get(inbox_uow: InboxUnitOfWork, item_id: int) -> AttentionItem:
    """The item with this id.

    Raises:
        NotFoundError: No such item.
    """
    item = inbox_uow.repository.get_by_id(item_id)
    if item is None:
        raise NotFoundError("Item not found")
    return item


@command_handler(ReconcileItems)
def reconcile_items(cmd: ReconcileItems, inbox_uow: InboxUnitOfWork) -> int:
    """Add what is new, update what is still reported, close what is not; returns how many items are new."""
    with inbox_uow:
        repository = inbox_uow.repository
        current = {fingerprint(cmd.provider_id, r.kind, r.ref): r for r in cmd.reported}
        existing = {i.fingerprint: i for i in repository.for_provider(cmd.provider_id)}
        created = 0
        for fp, reported in current.items():
            item = existing.get(fp)
            if item is None:
                repository.add(
                    AttentionItem.report(provider_id=cmd.provider_id, source=cmd.source, reported=reported, at=cmd.at)
                )
                created += 1
            else:
                item.refresh(reported, cmd.at)
        for fp, item in existing.items():
            if fp not in current:
                item.no_longer_reported(cmd.at)
        inbox_uow.commit()
        return created


@command_handler(DismissItem)
def dismiss_item(cmd: DismissItem, inbox_uow: InboxUnitOfWork) -> None:
    """Mark the item done by you."""
    with inbox_uow:
        _get(inbox_uow, cmd.item_id).dismiss(now())
        inbox_uow.commit()


@command_handler(SnoozeItem)
def snooze_item(cmd: SnoozeItem, inbox_uow: InboxUnitOfWork) -> None:
    """Hide the item until later; the time is checked before the item is looked up."""
    until = snooze_until(now(), hours=cmd.hours, until=cmd.until)
    with inbox_uow:
        _get(inbox_uow, cmd.item_id).snooze(until)
        inbox_uow.commit()


@command_handler(UnsnoozeItem)
def unsnooze_item(cmd: UnsnoozeItem, inbox_uow: InboxUnitOfWork) -> None:
    """Bring the item back if it is snoozed."""
    with inbox_uow:
        _get(inbox_uow, cmd.item_id).unsnooze()
        inbox_uow.commit()


@command_handler(MarkItemsSeen)
def mark_items_seen(cmd: MarkItemsSeen, inbox_uow: InboxUnitOfWork) -> None:
    """Mark the items that exist read (seen now) or unread."""
    with inbox_uow:
        at = now() if cmd.seen else None
        for item in inbox_uow.repository.with_ids(cmd.item_ids):
            item.mark_seen(at)
        inbox_uow.commit()


@command_handler(SaveItemDraft)
def save_item_draft(cmd: SaveItemDraft, inbox_uow: InboxUnitOfWork) -> None:
    """Keep the drafted reply on the item; saving again replaces it."""
    with inbox_uow:
        _get(inbox_uow, cmd.item_id).save_draft(cmd.text, cmd.run_id, now())
        inbox_uow.commit()


@command_handler(AskItemRedraft)
def ask_item_redraft(cmd: AskItemRedraft, inbox_uow: InboxUnitOfWork) -> None:
    """Keep your feedback in the draft's chat."""
    with inbox_uow:
        _get(inbox_uow, cmd.item_id).ask_redraft(cmd.feedback, now())
        inbox_uow.commit()


@command_handler(RunItemAction)
def run_item_action(cmd: RunItemAction, inbox_uow: InboxUnitOfWork) -> None:
    """Run the action through the provider CLI, without holding a transaction while the CLI runs.

    An action that does not apply to the item, or whose input is missing, is a ``DomainValidationError``.
    """
    with inbox_uow:
        item = inbox_uow.repository.detach(_get(inbox_uow, cmd.item_id))
    item.check_action(cmd.action, registry.ITEM_RULES)
    with ratelimit.for_provider(cmd.provider_kind or item.source):
        registry.adapter(item.source).perform(
            ItemRef(item.kind, str(item.ref), item.payload),
            cmd.action,
            cmd.config or {},
            status=cmd.status,
            text=cmd.text,
        )
