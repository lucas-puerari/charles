"""What the runner reads of a run's session: found by the run's link, else by its CLI's pid."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from charles.app import runs
from charles.app.runs import RunSessionProbe
from charles.core import clock
from charles.modules.sessions.service.ingest.conversation import Entry
from charles.modules.sessions.service.ingest.conversation import UnavailableError
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.service.runner import Turn
from tests.conftest import add_session


def add_run(database, session_id=None) -> int:
    with database.session() as db:
        task = Task(
            title="T", prompt="p", project_dir="/w", status="running", created_at=clock.now(), updated_at=clock.now()
        )
        task.session_id = session_id
        db.add(task)
        db.flush()
        return task.id


def test_turn_by_link_then_by_pid(database, settings):
    linked = add_session(database, cli="claude", external_id="a", status="waiting", requests=3)
    by_pid = add_session(database, cli="opencode", external_id="b", status="idle", requests=5, pid=77, online=True)
    add_session(database, cli="pi", external_id="c", pid=88)  # offline: its pid is not its process anymore
    probe = RunSessionProbe(database, settings.opencode_db)
    assert probe.turn(add_run(database, linked), 1) == Turn("waiting", 3)
    unlinked = add_run(database)
    assert probe.turn(unlinked, 77) == Turn("idle", 5)
    assert probe.turn(unlinked, 88) is None
    assert by_pid


def test_a_session_charles_recorded_has_not_started_until_its_cli_writes(database, settings):
    probe = RunSessionProbe(database, settings.opencode_db)
    recorded = add_session(database, cli="claude", external_id="r", status="running")  # no transcript, no request
    assert probe.turn(add_run(database, recorded), 1) == Turn("running", 0, started=False)
    written = add_session(database, cli="claude", external_id="w", source_path="/w.jsonl")
    assert probe.turn(add_run(database, written), 1).started
    asked = add_session(database, cli="pi", external_id="q", requests=1)
    assert probe.turn(add_run(database, asked), 1).started
    seen = add_session(database, cli="opencode", external_id="o")  # opencode keeps no transcript
    assert probe.turn(add_run(database, seen), 1).started


def test_last_answer(database, settings, monkeypatch):
    session = add_session(database, cli="claude", external_id="a", source_path="/t.jsonl")
    run = add_run(database, session)
    probe = RunSessionProbe(database, settings.opencode_db)
    entries = (
        Entry("assistant", None, "First."),
        Entry("tool_call", None, "{}", "Bash"),
        Entry("assistant", None, "Done: fixed it."),
        Entry("assistant", None, "  "),
        Entry("user", None, "thanks"),
    )
    since = datetime(2026, 11, 24, 13, 51, tzinfo=UTC)
    asked = []

    def read(cli, source_path, external_id, opencode_db, archived):
        asked.append((cli, source_path, external_id, opencode_db, archived()))
        return entries

    monkeypatch.setattr(runs.conversation, "read", read)
    assert probe.last_answer(run, 1, since) == "Done: fixed it."
    assert asked == [("claude", "/t.jsonl", "a", settings.opencode_db, None)]  # nothing archived of it
    entries = (Entry("user", None, "hi"),)
    assert probe.last_answer(run, 1, since) is None
    # a resumed session: the earlier run's answer is not this run's, even when this run wrote nothing yet
    earlier, later = since - timedelta(minutes=2), since + timedelta(seconds=5)
    entries = (Entry("assistant", earlier, "Lowering the batch size."), Entry("user", later, "Option 1"))
    assert probe.last_answer(run, 1, since) is None
    entries = (*entries, Entry("assistant", later.replace(tzinfo=None), "Done: one dependency."))
    assert probe.last_answer(run, 1, since) == "Done: one dependency."
    assert probe.last_answer(add_run(database), 999, since) is None

    def unreadable(*_args):
        raise UnavailableError("transcript not found")

    monkeypatch.setattr(runs.conversation, "read", unreadable)
    assert probe.last_answer(run, 1, since) is None
