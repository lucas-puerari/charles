"""Typing into a session's terminal and ending it: the stored session decides where, tmux is faked."""

import pytest

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.integrations.tmux import client as tmux
from charles.modules.sessions.domain.commands import CloseSessionTerminal
from charles.modules.sessions.domain.commands import SendSessionInput
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import LiveSession
from charles.modules.sessions.service.handlers import command_handlers as handlers
from tests.utils.fakes import FakeUnitOfWork


class Sessions:
    def __init__(self, *sessions: AgentSession) -> None:
        self.rows = dict(enumerate(sessions, start=1))

    def get_by_id(self, session_id: int) -> AgentSession | None:
        return self.rows.get(session_id)


def live(status="waiting", terminal="charles-claude-1") -> AgentSession:
    s = AgentSession(cli="claude", external_id="s1")
    s.mark_online(LiveSession("s1", 42, status=status, terminal=terminal))
    return s


class FakeTmux:
    def __init__(self, typing=False, fail=None) -> None:
        self.typing, self.fail = typing, fail
        self.sent: list[tuple] = []

    def someone_typing(self, name):
        return self.typing

    def send_keys(self, name, keys):
        self.sent.append(("keys", name, list(keys)))

    def send_text(self, name, text):
        if self.fail:
            raise tmux.TerminalError(self.fail)
        self.sent.append(("text", name, text))

    def close(self, name):
        self.sent.append(("close", name))
        return True


@pytest.fixture
def terminal(monkeypatch):
    fake = FakeTmux()
    for name in ("someone_typing", "send_keys", "send_text", "close"):
        monkeypatch.setattr(handlers.tmux, name, getattr(fake, name))
    return fake


def send(session, **kw):
    handlers.send_session_input(SendSessionInput(session_id=1, **kw), FakeUnitOfWork(Sessions(session)))


def test_picks_an_option_then_types_the_message(terminal):
    send(live(), choice=2, text="  and keep the tests  ")
    assert terminal.sent == [
        ("keys", "charles-claude-1", ["2"]),
        ("text", "charles-claude-1", "and keep the tests"),
    ]


def test_an_option_alone_and_a_message_alone(terminal):
    send(live(), choice=1)
    send(live(status="idle"), text="go on")
    assert terminal.sent == [
        ("keys", "charles-claude-1", ["1"]),
        ("keys", "charles-claude-1", []),
        ("text", "charles-claude-1", "go on"),
    ]


def test_nothing_to_send():
    with pytest.raises(DomainValidationError, match="Pick an option"):
        send(live(), text="   ")


def test_unknown_session():
    with pytest.raises(NotFoundError):
        handlers.send_session_input(SendSessionInput(session_id=9, text="x"), FakeUnitOfWork(Sessions()))


def test_read_only_and_working_sessions_are_refused(terminal):
    with pytest.raises(InvalidOperationError, match="Charles' terminal"):
        send(live(terminal=None), text="x")
    with pytest.raises(InvalidOperationError, match="working"):
        send(live(status="running"), text="x")
    assert terminal.sent == []


def test_an_option_out_of_range(terminal):
    with pytest.raises(DomainValidationError, match="1 to 9"):
        send(live(), choice=12)


def test_never_types_over_someone_at_the_terminal(terminal):
    terminal.typing = True
    with pytest.raises(InvalidOperationError, match="Someone is typing"):
        send(live(), text="x")
    assert terminal.sent == []


def test_a_tmux_failure_is_reported(terminal):
    terminal.fail = "can't find session"
    with pytest.raises(InvalidOperationError, match="could not type into the session: can't find session"):
        send(live(), text="x")


def test_close_ends_a_controllable_session_only(terminal):
    uow = FakeUnitOfWork(Sessions(live(), live(terminal=None)))
    handlers.close_session_terminal(CloseSessionTerminal(session_id=1), uow)
    assert terminal.sent == [("close", "charles-claude-1")]
    with pytest.raises(InvalidOperationError, match="Only a session running in Charles' terminal"):
        handlers.close_session_terminal(CloseSessionTerminal(session_id=2), uow)
    with pytest.raises(NotFoundError):
        handlers.close_session_terminal(CloseSessionTerminal(session_id=3), uow)
