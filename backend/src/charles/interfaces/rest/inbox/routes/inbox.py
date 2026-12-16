"""Inbox routes: the items that need you, what you do with them, and the sessions that are online."""

from typing import Any
from typing import cast

from fastapi import APIRouter
from fastapi import BackgroundTasks
from fastapi import Request
from fastapi import Response
from fastapi import status

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.app.dependencies import get_database
from charles.app.drafts import draft_item
from charles.app.drafts import queue_draft_command
from charles.app.sync import sync_provider
from charles.core.clock import now
from charles.database.engine import Database
from charles.integrations import ratelimit
from charles.integrations import registry
from charles.interfaces.rest.inbox.schemas.inbox import ActionIn
from charles.interfaces.rest.inbox.schemas.inbox import DraftIn
from charles.interfaces.rest.inbox.schemas.inbox import Inbox
from charles.interfaces.rest.inbox.schemas.inbox import ItemOut
from charles.interfaces.rest.inbox.schemas.inbox import RedraftIn
from charles.interfaces.rest.inbox.schemas.inbox import SeenIn
from charles.interfaces.rest.inbox.schemas.inbox import SnoozeIn
from charles.interfaces.rest.runs.schemas.run import run_out
from charles.interfaces.rest.sessions.schemas.sessions import to_out
from charles.modules.inbox import views
from charles.modules.inbox.domain.commands import AskItemRedraft
from charles.modules.inbox.domain.commands import DismissItem
from charles.modules.inbox.domain.commands import MarkItemsSeen
from charles.modules.inbox.domain.commands import RunItemAction
from charles.modules.inbox.domain.commands import SaveItemDraft
from charles.modules.inbox.domain.commands import SnoozeItem
from charles.modules.inbox.domain.commands import UnsnoozeItem
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.providers import views as provider_views
from charles.modules.providers.domain.catalog import BY_KIND
from charles.modules.providers.domain.catalog import item_kind
from charles.modules.sessions import views as session_views
from charles.modules.tasks import views as task_views
from charles.modules.tasks.domain.model import Task

router = APIRouter()

# What ItemOut copies from the item as stored; the rest is computed.
_STORED = (
    "id",
    "source",
    "kind",
    "title",
    "url",
    "project",
    "state",
    "snooze_until",
    "payload",
    "first_seen_at",
    "updated_at",
)


def _review_clean(item: AttentionItem, run: Task | None) -> bool:
    """The latest run ended well and found nothing to report on the head the merge request still has."""
    if run is None or run.status != "done" or not run.clean_sha:
        return False
    return item.payload.get("head_sha") == run.clean_sha


def _item_out(item: AttentionItem, runs: dict[int, Task]) -> ItemOut:
    run = runs.get(cast("int", item.id))
    spec, kind = BY_KIND.get(item.source), item_kind(item.kind)
    shown = registry.present(item.source, item.kind, item.ref, item.payload)
    return ItemOut(
        **{k: getattr(item, k) for k in _STORED},
        run=run_out(run) if run else None,
        review_clean=_review_clean(item, run),
        actions=item.actions(registry.ITEM_RULES),
        unread=item.is_unread(),
        source_name=spec.name if spec else item.source,
        brand=spec.brand if spec else None,
        kind_label=kind.label,
        session_label=kind.session_label,
        urgency=kind.urgency,
        work=kind.work,
        tab=kind.tab,
        blocking=kind.blocking,
        short_ref=shown.short_ref,
        group_key=shown.group_key,
    )


def _read(database: Database, item_id: int) -> ItemOut:
    with database.session() as session:
        item = views.get_item(session, item_id)
        return _item_out(item, task_views.latest_runs_for_items(session, [item_id]))


@router.get("")
def inbox(database: DatabaseDep) -> Inbox:
    """Open items, snoozed items (soonest back first) and the sessions that are online."""
    at = now()
    with database.session() as session:
        items = views.open_items(session, at)
        snoozed = views.snoozed_items(session, at)
        sessions = session_views.inbox_sessions(session)
        runs = task_views.latest_runs_for_items(session, [cast("int", i.id) for i in [*items, *snoozed]])
        return Inbox(
            items=[_item_out(i, runs) for i in items],
            snoozed=[_item_out(i, runs) for i in snoozed],
            sessions=[to_out(s) for s in sessions],
        )


def _provider_of(database: Database, item_id: int) -> tuple[str | None, dict[str, Any]]:
    """The item's provider kind and runtime config (``None`` and nothing when the provider is gone)."""
    with database.session() as session:
        item = views.get_item(session, item_id)
        provider = provider_views.provider_by_id(session, item.provider_id) if item.provider_id else None
        return (provider.kind, provider.runtime_config()) if provider else (None, {})


@router.get("/{item_id}/statuses")
def item_statuses(item_id: int, request: Request) -> list[str]:
    """The statuses the item can be moved to (``set_status``), as its provider lists them."""
    kind, config = _provider_of(get_database(request), item_id)
    if kind is None:
        return []
    with ratelimit.for_provider(kind):
        return registry.adapter(kind).statuses(config)


@router.post("/{item_id}/actions/{action}")
def run_action(  # ruff: ignore[too-many-parameters] - FastAPI injects each dependency as an argument
    item_id: int, action: str, body: ActionIn, request: Request, bus: MessageBusDep, background: BackgroundTasks
) -> ItemOut:
    """Approve, merge, change status or reply, through the provider's CLI; then refresh that provider.

    The refresh runs after the answer: a whole provider sync takes from seconds to minutes, and the write is
    done once the CLI returned. The item comes back as it was before the refresh; the inbox polls the rest.
    """
    database = get_database(request)
    kind, config = _provider_of(database, item_id)
    bus.handle(
        RunItemAction(
            item_id=item_id, action=action, provider_kind=kind, config=config, status=body.status, text=body.text
        )
    )
    if kind:
        background.add_task(sync_provider, database, bus, kind, request.app.state.integration_factory)
    return _read(database, item_id)


@router.post("/{item_id}/draft", status_code=status.HTTP_202_ACCEPTED)
def draft_reply(item_id: int, database: DatabaseDep, bus: MessageBusDep, body: RedraftIn | None = None) -> ItemOut:
    """Start a read-only run that drafts a reply to the item; its draft lands on the item (``payload.draft``).

    With ``body`` it drafts again from your edits and feedback; the feedback joins the draft's chat once the run
    is queued. 409 while a run on the item is at work.
    """
    body = body or RedraftIn()
    with database.session() as session:
        command = queue_draft_command(session, item_id, current=body.current, feedback=body.feedback)
    bus.handle(command)
    if body.feedback and body.feedback.strip():
        bus.handle(AskItemRedraft(item_id=item_id, feedback=body.feedback))
    return _read(database, item_id)


@router.post("/drafts", status_code=status.HTTP_204_NO_CONTENT)
def save_draft(body: DraftIn, database: DatabaseDep, bus: MessageBusDep) -> Response:
    """A run saves the reply it drafted (``charles draft``) on the item it started from; saving again replaces it."""
    with database.session() as session:
        item_id = draft_item(session, body.run_id)
    bus.handle(SaveItemDraft(item_id=item_id, text=body.text, run_id=body.run_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{item_id}/done")
def item_done(item_id: int, database: DatabaseDep, bus: MessageBusDep) -> ItemOut:
    """Dismiss an item (it stays dismissed while the source keeps reporting it)."""
    bus.handle(DismissItem(item_id=item_id))
    return _read(database, item_id)


@router.post("/{item_id}/snooze")
def item_snooze(item_id: int, body: SnoozeIn, database: DatabaseDep, bus: MessageBusDep) -> ItemOut:
    """Hide an item until later (at most 90 days)."""
    bus.handle(SnoozeItem(item_id=item_id, hours=body.hours, until=body.until))
    return _read(database, item_id)


@router.post("/{item_id}/unsnooze")
def item_unsnooze(item_id: int, database: DatabaseDep, bus: MessageBusDep) -> ItemOut:
    """Bring a snoozed item back now."""
    bus.handle(UnsnoozeItem(item_id=item_id))
    return _read(database, item_id)


@router.post("/seen", status_code=status.HTTP_204_NO_CONTENT)
def items_seen(body: SeenIn, bus: MessageBusDep) -> Response:
    """Mark items read (seen now) or unread; unknown ids are ignored."""
    bus.handle(MarkItemsSeen(item_ids=tuple(body.ids), seen=body.seen))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
