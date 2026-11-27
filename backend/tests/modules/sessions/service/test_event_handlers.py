"""Sessions event handlers through the bus, on SQLite: the sessions of the runs Charles starts."""

from charles.app.bootstrap import bootstrap
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.tasks.domain.events import RunStarted
from charles.modules.tasks.domain.model import Task
from tests.conftest import add_session
from tests.utils.proposals import run_row


def started(database, run_id, cli, external_id, workdir="/w", title="Fix"):
    bootstrap(database).handle(
        RunStarted(run_id=run_id, cli=cli, session_external_id=external_id, workdir=workdir, title=title)
    )


def test_a_run_gets_its_session_created_or_reused(database, tmp_path):
    existing = add_session(database, cli="claude", external_id="ext-1")
    first, second, third = (run_row(database, tmp_path, status="running") for _ in range(3))
    started(database, first, "claude", "ext-1", workdir="/w/wt")
    started(database, second, "pi", "new", title="x" * 400)
    started(database, third, "pi", None)  # its CLI was given no session id
    with database.session() as db:
        assert db.get(Task, first).session_id == existing
        created = db.get(Task, second).session_id
        session = db.get(AgentSession, created)
        assert (session.cli, session.origin, session.project_dir, session.status) == ("pi", "charles", "/w", "running")
        assert db.get(AgentSession, existing).project_dir == "/w/wt"
        assert db.get(Task, third).session_id is None


def test_a_run_gone_meanwhile_is_not_linked(database):
    started(database, 999, "pi", "orphan")
    with database.session() as db:
        assert db.query(AgentSession).filter_by(external_id="orphan").one().origin == "charles"


def test_a_session_seen_in_a_run_terminal_is_that_run_s_once(database, tmp_path):
    from charles.modules.sessions.service.ingest import processes

    run = run_row(database, tmp_path, status="running")
    bus = bootstrap(database)
    processes.mark_live(bus, "codex", {"cx-1": processes.Live(pid=42)}, {42: f"charles-run-{run}"})
    processes.mark_live(bus, "codex", {"cx-1": processes.Live(pid=42)}, {42: f"charles-run-{run}"})  # seen again
    processes.mark_live(bus, "codex", {"cx-2": processes.Live(pid=43)}, {43: "charles-codex-1"})  # charles run
    with database.session() as db:
        session = db.query(AgentSession).filter_by(external_id="cx-1").one()
        assert (session.origin, db.get(Task, run).session_id) == ("charles", session.id)
        assert db.query(AgentSession).filter_by(external_id="cx-2").one().origin == "charles-run"
