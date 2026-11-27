"""Sessions command handlers: one transaction per command, as each ingest pass had before.

Typing into a session's terminal reads the session in a transaction, then calls tmux once it is closed.
"""

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.core.registry import command_handler
from charles.integrations.agent_cli.keys import choice_keys
from charles.integrations.tmux import client as tmux
from charles.modules.sessions.domain.commands import ApplySessionDelta
from charles.modules.sessions.domain.commands import ApplySessionTotals
from charles.modules.sessions.domain.commands import ArchiveSnapshot
from charles.modules.sessions.domain.commands import BackfillTranscript
from charles.modules.sessions.domain.commands import CloseSessionTerminal
from charles.modules.sessions.domain.commands import CompactTranscript
from charles.modules.sessions.domain.commands import ForgetTranscripts
from charles.modules.sessions.domain.commands import MarkLive
from charles.modules.sessions.domain.commands import SendSessionInput
from charles.modules.sessions.domain.model import NOT_RUNNING
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.repository import SessionRepository
from charles.modules.sessions.service.unit_of_work import SessionsUnitOfWork


def _apply(
    repository: SessionRepository, session: AgentSession, delta: SessionDelta, *, live_owns_status: bool
) -> None:
    """Merge ``delta`` into the session and book its usage on each day."""
    for day, usage in session.apply(delta, live_owns_status=live_owns_status).items():
        repository.book_usage(session, day, usage)


@command_handler(ApplySessionDelta)
def apply_session_delta(cmd: ApplySessionDelta, sessions_uow: SessionsUnitOfWork) -> None:
    """Merge a transcript chunk into its session and archive its bytes (after a reset when the source restarted).

    Then move the source's cursor past it, in the same transaction: the archive and the cursor never disagree.
    """
    with sessions_uow:
        repository = sessions_uow.repository
        cursor = repository.cursor(cmd.source, cmd.key)
        session = repository.get_or_create(cmd.cli, cmd.external_id)
        if cmd.restart:
            session.reset_usage()
            repository.clear_usage(session)
            repository.clear_transcript(session)
        if cmd.chunk is not None:
            repository.add_transcript(session, [cmd.chunk])
        _apply(repository, session, cmd.delta, live_owns_status=cmd.live_owns_status)
        cursor.advance(offset=cmd.offset, size=cmd.size, mtime=cmd.mtime, state=cmd.state)
        sessions_uow.commit()


@command_handler(ApplySessionTotals)
def apply_session_totals(cmd: ApplySessionTotals, sessions_uow: SessionsUnitOfWork) -> int:
    """Bring each session to its reported totals and move the source's cursor. Returns how many were updated."""
    with sessions_uow:
        repository = sessions_uow.repository
        for totals in cmd.sessions:
            session = repository.get_or_create(cmd.cli, totals.external_id)
            _apply(repository, session, session.delta_to(totals), live_owns_status=True)
        cursor = repository.cursor(cmd.source, cmd.key)
        cursor.state = {**cursor.state, "last_updated_ms": cmd.last_updated_ms}
        sessions_uow.commit()
    return len(cmd.sessions)


@command_handler(ArchiveSnapshot)
def archive_snapshot(cmd: ArchiveSnapshot, sessions_uow: SessionsUnitOfWork) -> None:
    """Replace the session's archived transcript with the snapshot."""
    with sessions_uow:
        repository = sessions_uow.repository
        session = repository.get_or_create(cmd.cli, cmd.external_id)
        repository.clear_transcript(session)
        repository.add_transcript(session, [] if cmd.chunk is None else [cmd.chunk], version=cmd.version)
        sessions_uow.commit()


def _session(repository: SessionRepository, session_id: int) -> AgentSession:
    session = repository.get_by_id(session_id)
    if session is None:
        raise NotFoundError("Session not found")
    return session


@command_handler(BackfillTranscript)
def backfill_transcript(cmd: BackfillTranscript, sessions_uow: SessionsUnitOfWork) -> None:
    """Archive the opening bytes of the session's source."""
    with sessions_uow:
        repository = sessions_uow.repository
        repository.add_transcript(_session(repository, cmd.session_id), [cmd.chunk])
        sessions_uow.commit()


@command_handler(CompactTranscript)
def compact_transcript(cmd: CompactTranscript, sessions_uow: SessionsUnitOfWork) -> None:
    """Swap chunks of the session's archive for fewer ones holding the same bytes."""
    with sessions_uow:
        repository = sessions_uow.repository
        repository.replace_chunks(_session(repository, cmd.session_id), cmd.starts, cmd.chunks)
        sessions_uow.commit()


@command_handler(ForgetTranscripts)
def forget_transcripts(cmd: ForgetTranscripts, sessions_uow: SessionsUnitOfWork) -> int:
    """Drop the sessions' archived transcripts. Returns how many sessions had one."""
    with sessions_uow:
        repository = sessions_uow.repository
        forgotten = 0
        for session_id in cmd.session_ids:
            session = repository.get_by_id(session_id)
            if session is not None:
                repository.clear_transcript(session)
                forgotten += 1
        sessions_uow.commit()
    return forgotten


@command_handler(MarkLive)
def mark_live(cmd: MarkLive, sessions_uow: SessionsUnitOfWork) -> int:
    """Mark the live sessions of a CLI online, its other online sessions offline. Returns how many changed."""
    changed = 0
    with sessions_uow:
        repository = sessions_uow.repository
        live_ids = {live.external_id for live in cmd.live}
        for live in cmd.live:
            changed += repository.get_or_create(cmd.cli, live.external_id).mark_online(live)
        for session in repository.online(cmd.cli):
            if session.external_id not in live_ids:
                session.mark_offline()
                changed += 1
        sessions_uow.commit()
    return changed


@command_handler(SendSessionInput)
def send_session_input(cmd: SendSessionInput, sessions_uow: SessionsUnitOfWork) -> None:
    """Pick an option and/or type a message into the session's terminal (Charles' tmux), outside any transaction.

    The terminal comes from the stored session, never from the caller. Refused (``InvalidOperationError``) when the
    session is not running or working, or when someone typed in its terminal in the last
    seconds: the person at the terminal goes first, and Charles never types over them.
    """
    text = (cmd.text or "").strip() or None
    if text is None and cmd.choice is None:
        raise DomainValidationError("Pick an option or write a message")
    with sessions_uow:
        session = sessions_uow.repository.get_by_id(cmd.session_id)
        if session is None:
            raise NotFoundError("Session not found")
        target, cli = session.check_input(), session.cli
    try:
        keys = choice_keys(cli, cmd.choice) if cmd.choice is not None else []
    except ValueError as exc:
        raise DomainValidationError(str(exc)) from exc
    if tmux.someone_typing(target):
        raise InvalidOperationError("Someone is typing in the session's terminal: try again in a few seconds")
    try:
        tmux.send_keys(target, keys)
        if text is not None:
            tmux.send_text(target, text)
    except tmux.TerminalError as exc:
        raise InvalidOperationError(f"Charles could not type into the session: {exc}") from exc


@command_handler(CloseSessionTerminal)
def close_session_terminal(cmd: CloseSessionTerminal, sessions_uow: SessionsUnitOfWork) -> None:
    """End the session's CLI by closing its terminal; ``InvalidOperationError`` when it is not running."""
    with sessions_uow:
        session = sessions_uow.repository.get_by_id(cmd.session_id)
        if session is None:
            raise NotFoundError("Session not found")
        if not session.controllable:
            raise InvalidOperationError(NOT_RUNNING)
        target = session.terminal or ""
    tmux.close(target)
