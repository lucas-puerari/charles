"""Sessions routes: the list, one session, a page of its conversation, its changes, and typing into one.

The conversation is read now from the CLI's files, else from Charles' archive; the changes are read now and never
stored. Only a session running in Charles' terminal can be typed into or ended from here.
"""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter
from fastapi import Query
from fastapi import status

from charles.app.dependencies import DatabaseDep
from charles.app.dependencies import MessageBusDep
from charles.app.dependencies import SettingsDep
from charles.app.runs import enabled_clis
from charles.app.settings import AGENT_CLIS
from charles.app.settings import Settings
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.database.engine import Database
from charles.integrations.agent_cli import context
from charles.integrations.agent_cli.keys import screen_options
from charles.integrations.git import changes as git_changes
from charles.integrations.tmux import client as tmux
from charles.interfaces.rest.sessions.schemas.sessions import ChangesOut
from charles.interfaces.rest.sessions.schemas.sessions import ConversationEntry
from charles.interfaces.rest.sessions.schemas.sessions import ConversationPage
from charles.interfaces.rest.sessions.schemas.sessions import FileChangeOut
from charles.interfaces.rest.sessions.schemas.sessions import ScreenOptionOut
from charles.interfaces.rest.sessions.schemas.sessions import ScreenOut
from charles.interfaces.rest.sessions.schemas.sessions import SessionFilter
from charles.interfaces.rest.sessions.schemas.sessions import SessionInput
from charles.interfaces.rest.sessions.schemas.sessions import SessionOut
from charles.interfaces.rest.sessions.schemas.sessions import SessionPage
from charles.interfaces.rest.sessions.schemas.sessions import to_out
from charles.modules.sessions import views
from charles.modules.sessions.domain.commands import CloseSessionTerminal
from charles.modules.sessions.domain.commands import SendSessionInput
from charles.modules.sessions.domain.model import NOT_RUNNING
from charles.modules.sessions.service import archive
from charles.modules.sessions.service.ingest import conversation

router = APIRouter()


def _readable(cli: str, enabled: frozenset[str]) -> bool:
    """May Charles read this CLI's files? Not when it is an agent CLI turned off (an unknown CLI is not one)."""
    return cli in enabled or cli not in AGENT_CLIS


def _windows(settings: Settings) -> dict[str, int]:
    """Context windows of the models the CLIs' catalogs on this machine know."""
    return context.windows(settings.model_catalogs)


def _out(
    listing: views.SessionListing,
    settings: Settings,
    enabled: frozenset[str],
    windows: dict[str, int],
    database: Database,
) -> SessionOut:
    """A session in its wire shape; an untitled one also gets its first prompt to be named by (enabled CLIs only)."""
    row = listing.session
    readable = not row.title and _readable(row.cli, enabled)
    head = archive.Source(database, row.id).head
    prompt = (
        conversation.first_prompt(row.cli, row.source_path, row.external_id, settings.opencode_db, head)
        if readable
        else None
    )
    return to_out(listing, first_prompt=prompt, context_window=context.context_window(row.model, windows))


@router.get("")
def list_sessions(database: DatabaseDep, settings: SettingsDep, f: Annotated[SessionFilter, Query()]) -> SessionPage:
    """Sessions: online first, then most recently active."""
    filters, enabled = views.SessionFilters(**f.model_dump()), enabled_clis(database)
    with database.session() as session:
        listings, total = views.list_sessions(session, filters)
        windows = _windows(settings)
        items = [_out(listing, settings, enabled, windows, database) for listing in listings]
        return SessionPage(items=items, total=total)


@router.get("/{session_id}")
def get_session(session_id: int, database: DatabaseDep, settings: SettingsDep) -> SessionOut:
    """One session."""
    with database.session() as session:
        listing = views.get_session(session, session_id)
        if listing is None:
            raise NotFoundError("Session not found")
        return _out(listing, settings, enabled_clis(database), _windows(settings), database)


@router.get("/{session_id}/conversation")
def get_conversation(
    session_id: int,
    settings: SettingsDep,
    database: DatabaseDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> ConversationPage:
    """A page of the session's conversation, read from its CLI's files now, else from what Charles archived."""
    with database.session() as session:
        listing = views.get_session(session, session_id)
        if listing is None:
            raise NotFoundError("Session not found")
        row = listing.session
        cli, source_path, external_id = row.cli, row.source_path, row.external_id
    if not _readable(cli, enabled_clis(database)):
        return ConversationPage(items=[], total=0, available=False, reason=f"{cli} is turned off in Charles")
    try:
        entries = conversation.read(
            cli, source_path, external_id, settings.opencode_db, archive.Source(database, session_id).read
        )
    except conversation.UnavailableError as exc:
        return ConversationPage(items=[], total=0, available=False, reason=exc.reason)
    items = [ConversationEntry.model_validate(asdict(e)) for e in entries[offset : offset + limit]]
    return ConversationPage(items=items, total=len(entries), available=True, reason=None)


@router.get("/{session_id}/changes")
def get_changes(session_id: int, database: DatabaseDep) -> ChangesOut:
    """The files the session changed in its folder and their diffs, read with git now and never stored.

    A run's worktree is compared with the commit the run started from; any other folder with its last commit.
    """
    with database.session() as session:
        listing = views.get_session(session, session_id)
        if listing is None:
            raise NotFoundError("Session not found")
        project_dir = listing.session.project_dir
    if not project_dir:
        return ChangesOut(available=False, reason="The session has no folder", base=None, files=[], truncated=False)
    try:
        found = git_changes.read_changes(project_dir)
    except git_changes.ChangesUnavailableError as exc:
        return ChangesOut(available=False, reason=exc.reason, base=None, files=[], truncated=False)
    return ChangesOut(
        available=True,
        reason=None,
        base=found.base,
        files=[FileChangeOut.model_validate(asdict(f)) for f in found.files],
        truncated=found.truncated,
    )


@router.post("/{session_id}/input", status_code=status.HTTP_204_NO_CONTENT)
def send_input(session_id: int, body: SessionInput, bus: MessageBusDep) -> None:
    """Pick an option and/or send a message to a session in Charles' terminal.

    409 when it is not running, working, or someone is typing in its terminal.
    """
    bus.handle(SendSessionInput(session_id=session_id, text=body.text, choice=body.choice))


@router.post("/{session_id}/close", status_code=status.HTTP_204_NO_CONTENT)
def close_session(session_id: int, bus: MessageBusDep) -> None:
    """End a session in Charles' terminal (a run in it ends too); 409 when it is not running."""
    bus.handle(CloseSessionTerminal(session_id=session_id))


# The lines of a session's screen the console shows: enough for a question and its options.
SCREEN_LINES = 20


@router.get("/{session_id}/screen")
def get_screen(session_id: int, database: DatabaseDep) -> ScreenOut:
    """What a session in Charles' terminal shows now, and the numbered options on it.

    Its CLI may not have written a question it waits on to its transcript yet (Claude Code writes it once
    answered): the screen has it. Read now, never stored. 409 when it is not running.
    """
    with database.session() as session:
        row = views.find_session(session, session_id)
        if row is None:
            raise NotFoundError("Session not found")
        if not row.controllable:
            raise InvalidOperationError(NOT_RUNNING)
        target = row.terminal or ""
    try:
        text = tmux.screen(target)
    except tmux.TerminalError as exc:
        raise InvalidOperationError(f"Charles could not read the session's terminal: {exc}") from exc
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return ScreenOut(
        text="\n".join(lines[-SCREEN_LINES:]),
        options=[ScreenOptionOut(number=o.number, label=o.label, detail=o.detail) for o in screen_options(text)],
    )
