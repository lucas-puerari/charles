import json
import sqlite3

from sqlalchemy import select

from charles.app.bootstrap import bootstrap
from charles.modules.sessions import views
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.service import archive
from charles.modules.sessions.service.ingest import conversation
from charles.modules.sessions.service.ingest import opencode
from charles.modules.sessions.service.ingest import processes
from tests.conftest import fake_ps

SCHEMA = """
CREATE TABLE session (
  id TEXT PRIMARY KEY, directory TEXT, title TEXT, model TEXT,
  time_created INTEGER, time_updated INTEGER, cost REAL,
  tokens_input INTEGER, tokens_output INTEGER, tokens_cache_read INTEGER, tokens_cache_write INTEGER
)
"""
DAY_MS = 1_794_000_000_000
MESSAGES = "CREATE TABLE IF NOT EXISTS message (id TEXT, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT)"

PARTS = "CREATE TABLE IF NOT EXISTS part (id TEXT, message_id TEXT, session_id TEXT, time_created INTEGER, data TEXT)"


def make_db(path, rows):
    conn = sqlite3.connect(path)
    conn.execute(SCHEMA)
    conn.execute(MESSAGES)
    conn.execute(PARTS)
    conn.executemany("INSERT INTO session VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()


def update(path, sid, updated, cache_read, cost):
    conn = sqlite3.connect(path)
    conn.execute(
        "UPDATE session SET time_updated=?, tokens_cache_read=?, cost=? WHERE id=?", (updated, cache_read, cost, sid)
    )
    conn.commit()
    conn.close()


def test_missing_db(database, tmp_path):
    assert opencode.scan(database, tmp_path / "none.db", bootstrap(database)) == 0


def test_unreadable_db_is_reported_not_raised(database, tmp_path):
    path = tmp_path / "bad.db"
    path.write_text("not sqlite")
    assert opencode.scan(database, path, bootstrap(database)) == 0


def test_ingest_and_incremental_delta(database, tmp_path):
    path = tmp_path / "oc.db"
    make_db(
        path,
        [
            (
                "s1",
                "/w/a",
                "Title A",
                '{"id":"big-pickle","providerID":"opencode"}',
                DAY_MS,
                DAY_MS + 1,
                1.5,
                10,
                20,
                100,
                5,
            ),
            ("s2", "/w/b", "Title B", "plain-model", DAY_MS, DAY_MS + 2, None, None, None, None, None),
            ("s3", "/w/c", "C", '{"x":1}', DAY_MS, DAY_MS + 3, 0, 0, 0, 0, 0),
            ("s4", "/w/d", "D", '{"id":"m"}', DAY_MS, DAY_MS + 4, 0, 0, 0, 0, 0),
            ("s5", "/w/e", "E", None, DAY_MS, DAY_MS + 5, 0, 0, 0, 0, 0),
        ],
    )
    assert opencode.scan(database, path, bootstrap(database)) == 5
    assert opencode.scan(database, path, bootstrap(database)) == 0
    update(path, "s1", DAY_MS + 10, 300, 2.0)
    assert opencode.scan(database, path, bootstrap(database)) == 1
    with database.session() as db:
        rows = {r.external_id: r for r in db.scalars(select(AgentSession)).all()}
        assert rows["s1"].model == "opencode/big-pickle"
        assert rows["s2"].model == "plain-model"
        assert rows["s3"].model is None
        assert rows["s4"].model == "m"
        assert rows["s5"].model is None
        assert rows["s1"].cache_read == 300
        assert rows["s1"].cost == 2.0
        assert rows["s1"].project_dir == "/w/a"
        assert rows["s1"].status == "idle"
        daily = db.scalars(select(SessionUsageDaily).where(SessionUsageDaily.session_id == rows["s1"].id)).all()
        assert sum(d.cache_read for d in daily) == 300


def test_the_context_is_the_last_answer_that_sent_tokens(database, tmp_path):
    path = tmp_path / "oc.db"
    make_db(
        path,
        [
            ("s1", "/w", "t", None, DAY_MS, DAY_MS + 1, 0, 1, 1, 1, 1),
            ("s2", "/w", "t", None, DAY_MS, DAY_MS + 2, 0, 0, 0, 0, 0),
        ],
    )
    answer = '{"role": "assistant", "tokens": {"input": %d, "cache": {"read": 40, "write": 2}}}'
    add_messages(
        path,
        [
            ("m1", "s1", DAY_MS, DAY_MS, answer % 10),
            ("m2", "s1", DAY_MS + 1, DAY_MS + 1, answer % 7),
            ("m3", "s1", DAY_MS + 2, DAY_MS + 2, answer % 0),  # still answering: no tokens yet
            ("m4", "s1", DAY_MS + 3, DAY_MS + 3, '{"role": "user"}'),
        ],
    )
    opencode.scan(database, path, bootstrap(database))
    with database.session() as db:
        rows = {r.external_id: r.context_tokens for r in db.scalars(select(AgentSession)).all()}
    assert rows == {"s1": 7 + 40 + 2, "s2": 0}


def test_plugin_status_is_kept(database, tmp_path):
    from tests.conftest import add_session

    path = tmp_path / "oc.db"
    make_db(path, [("s1", "/w", "t", None, DAY_MS, DAY_MS + 1, 0, 1, 1, 1, 1)])
    add_session(database, cli="opencode", external_id="s1", status="running", pid=5)
    opencode.scan(database, path, bootstrap(database))
    with database.session() as db:
        assert db.scalar(select(AgentSession)).status == "running"


def test_batches(database, tmp_path, monkeypatch):
    monkeypatch.setattr(opencode, "BATCH", 2)
    path = tmp_path / "oc.db"
    make_db(path, [(f"s{i}", "/w", "t", None, DAY_MS, DAY_MS + i, 0, 1, 1, 1, 1) for i in range(1, 6)])
    assert opencode.scan(database, path, bootstrap(database)) == 5


def add_messages(path, rows):
    conn = sqlite3.connect(path)
    conn.execute(MESSAGES)
    conn.executemany("INSERT INTO message VALUES (?,?,?,?,?)", rows)
    conn.commit()
    conn.close()


def test_message_status():
    done = '{"role": "assistant", "finish": "stop", "time": {"completed": 1}}'
    assert opencode.message_status(done) == "idle"
    assert (
        opencode.message_status('{"role": "assistant", "finish": "tool-calls", "time": {"completed": 1}}') == "running"
    )
    assert opencode.message_status('{"role": "assistant", "time": {"created": 1}}') == "running"  # still answering
    assert opencode.message_status('{"role": "user"}') == "running"
    assert opencode.message_status('{"role": "assistant", "error": {"name": "x"}}') == "error"
    for bad in (None, "", "nope", "[1]"):
        assert opencode.message_status(bad) is None


def test_live_sessions_follow_running_processes(database, tmp_path, monkeypatch):
    path = tmp_path / "oc.db"
    make_db(
        path,
        [
            ("new", "/work/proj", "t", None, DAY_MS, DAY_MS + 9, 0, 1, 1, 1, 1),
            ("old", "/work/proj", "t", None, DAY_MS, DAY_MS + 1, 0, 1, 1, 1, 1),
            ("idle-msg", "/other", "t", None, DAY_MS, DAY_MS + 1, 0, 1, 1, 1, 1),
        ],
    )
    add_messages(
        path,
        [
            ("m1", "new", 1, 1, '{"role": "user"}'),
            ("m2", "new", 2, 2, '{"role": "assistant", "finish": "stop", "time": {"completed": 3}}'),
        ],
    )
    assert opencode.scan_live(path, bootstrap(database), {51: "/work/proj", 52: "/nowhere"}) == 1
    with database.session() as db:
        rows = {r.external_id: (r.online, r.pid, r.status) for r in db.scalars(select(AgentSession))}
    assert rows == {"new": (True, 51, "idle")}  # one process: only the most recently updated session there
    assert opencode.scan_live(path, bootstrap(database), {51: "/work/proj"}) == 0
    add_messages_more = sqlite3.connect(path)
    add_messages_more.execute("INSERT INTO message VALUES ('m3', 'new', 4, 4, '{\"role\": \"user\"}')")
    add_messages_more.commit()
    add_messages_more.close()
    assert opencode.scan_live(path, bootstrap(database), {51: "/work/proj"}) == 1  # a new prompt: working again
    asking = sqlite3.connect(path)
    asking.executemany(
        "INSERT INTO part VALUES (?, 'm3', 'new', 5, ?)",
        [
            ("p1", '{"type": "tool", "tool": "question", "state": {"status": "completed"}}'),
            ("p2", "not json"),
            ("p3", '{"type": "tool", "tool": "question", "state": {"status": "running"}}'),
        ],
    )
    asking.commit()
    asking.close()
    assert opencode.scan_live(path, bootstrap(database), {51: "/work/proj"}) == 1
    with database.session() as db:
        assert db.scalar(select(AgentSession)).status == "waiting"  # a question still without its answer
    assert opencode.scan_live(path, bootstrap(database), {}) == 1  # the process ended
    with database.session() as db:
        assert not db.scalar(select(AgentSession)).online

    monkeypatch.setattr(processes, "run", fake_ps)
    assert opencode.scan_live(path, bootstrap(database)) == 1
    assert (
        opencode.scan_live(tmp_path / "missing.db", bootstrap(database), {51: "/work/proj"}) == 1
    )  # no db: nothing online


def test_live_scan_survives_an_unreadable_db(database, tmp_path):
    path = tmp_path / "oc.db"
    path.write_text("not a database")
    assert opencode.scan_live(path, bootstrap(database), {51: "/work/proj"}) == 0
    make_db(tmp_path / "no-messages.db", [("s", "/work/proj", "t", None, DAY_MS, DAY_MS, 0, 1, 1, 1, 1)])
    conn = sqlite3.connect(tmp_path / "no-messages.db")
    conn.execute("DROP TABLE message")
    conn.commit()
    conn.close()
    assert (
        opencode.scan_live(tmp_path / "no-messages.db", bootstrap(database), {51: "/work/proj"}) == 0
    )  # no message table


def test_process_helpers_never_raise():
    assert processes.run(["/nonexistent/binary"]) == ""
    assert processes.run(["/bin/echo", "ok"]).strip() == "ok"
    assert processes.by_cwd({1: "/a", 3: "/a", 2: "/b"}) == {"/a": [3, 1], "/b": [2]}


def session_row(sid: str, updated: int) -> tuple:
    return (sid, "/w", "t", None, updated, updated, 0.0, 0, 0, 0, 0)


def add_parts(path, rows):
    """``(message id, session id, role, part id, time, part data)`` rows."""
    conn = sqlite3.connect(path)
    for mid, sid, role, pid, ts, data in rows:
        conn.execute("INSERT INTO message VALUES (?,?,?,?,?)", (mid, sid, ts, ts, json.dumps({"role": role})))
        conn.execute("INSERT INTO part VALUES (?,?,?,?,?)", (pid, mid, sid, ts, json.dumps(data)))
    conn.commit()
    conn.close()


class TestArchive:
    NOW = DAY_MS + 10 * opencode.QUIET_MS

    def entries(self, database, sid):
        with database.session() as db:
            session = db.scalar(select(AgentSession).filter_by(cli="opencode", external_id=sid))
            kept = views.transcript(db, session.id)
        return conversation.from_archive("opencode", archive.unpack(kept.chunks)), kept.version

    def test_a_quiet_session_is_archived_as_opencode_reads_it(self, database, tmp_path):
        path = tmp_path / "oc.db"
        make_db(path, [session_row("s1", DAY_MS), session_row("busy", self.NOW - 1000)])
        add_parts(path, [
            ("m1", "s1", "user", "p1", DAY_MS, {"type": "text", "text": "hi"}),
            ("m2", "s1", "assistant", "p2", DAY_MS + 1, {"type": "text", "text": "yo"}),
        ])  # fmt: skip
        assert opencode.archive_quiet(database, path, bootstrap(database), self.NOW) == 1  # not the busy one
        entries, version = self.entries(database, "s1")
        assert entries == read_opencode_shape(path, "s1")
        assert version == DAY_MS
        assert opencode.archive_quiet(database, path, bootstrap(database), self.NOW) == 0  # unchanged

        add_parts(path, [("m3", "s1", "user", "p3", DAY_MS + 2, {"type": "text", "text": "again"})])
        update(path, "s1", DAY_MS + 5, 0, 0.0)
        assert opencode.archive_quiet(database, path, bootstrap(database), self.NOW) == 1
        entries, version = self.entries(database, "s1")
        assert ([e.text for e in entries], version) == (["hi", "yo", "again"], DAY_MS + 5)  # replaced, not added

    def test_an_empty_session_is_archived_once_and_a_pass_is_bounded(self, database, tmp_path, monkeypatch):
        monkeypatch.setattr(opencode, "ARCHIVE_BATCH", 2)
        path = tmp_path / "oc.db"
        make_db(path, [session_row(f"s{i}", DAY_MS + i) for i in range(3)])
        bus = bootstrap(database)
        assert [opencode.archive_quiet(database, path, bus, self.NOW) for _ in range(3)] == [2, 1, 0]
        assert self.entries(database, "s0") == ([], DAY_MS)

    def test_scan_archives_and_survives_a_snapshot_it_cannot_read(self, database, tmp_path):
        path = tmp_path / "oc.db"
        make_db(path, [session_row("s1", DAY_MS)])
        assert opencode.scan(database, path, bootstrap(database), self.NOW) == 1
        assert self.entries(database, "s1") == ([], DAY_MS)
        conn = sqlite3.connect(path)
        conn.execute("DROP TABLE part")
        conn.execute("UPDATE session SET time_updated = ?", (DAY_MS + 1,))
        conn.commit()
        conn.close()
        assert opencode.scan(database, path, bootstrap(database), self.NOW) == 1  # the usage still comes in


def test_sessions_the_retention_drops_are_not_archived_and_the_newest_go_first(database, tmp_path, monkeypatch):
    monkeypatch.setattr(opencode, "ARCHIVE_BATCH", 1)
    path = tmp_path / "oc.db"
    old, new = DAY_MS, DAY_MS + 200 * 86_400_000
    make_db(path, [session_row("old", old), session_row("new", new), session_row("kept", old + 1)])
    bus = bootstrap(database)
    opencode.scan(database, path, bus, new + opencode.QUIET_MS + 1, retention_days=180)  # the newest first
    assert TestArchive().entries(database, "new")[1] == new
    with database.session() as db:  # "kept" is a session the console shows: it keeps its archive
        db.scalar(select(AgentSession).filter_by(external_id="kept")).origin = "charles"
        db.commit()
    now = new + opencode.QUIET_MS + 1
    assert [opencode.archive_quiet(database, path, bus, now, 180) for _ in range(3)] == [1, 0, 0]
    assert TestArchive().entries(database, "kept")[1] == old + 1
    with database.session() as db:
        assert views.transcript(db, db.scalar(select(AgentSession.id).filter_by(external_id="old"))) is None
    assert opencode.archive_quiet(database, path, bus, now) == 1  # no retention: kept as well


def read_opencode_shape(path, sid):
    """The entries ``conversation.read_opencode`` gives, on this test's smaller opencode schema."""
    conn = sqlite3.connect(path)
    rows = conn.execute(
        "SELECT m.data, p.data, p.time_created FROM part p JOIN message m ON m.id = p.message_id"
        " WHERE p.session_id = ? ORDER BY m.time_created, m.id, p.time_created, p.id",
        (sid,),
    ).fetchall()
    conn.close()
    return conversation.opencode_entries(rows)
