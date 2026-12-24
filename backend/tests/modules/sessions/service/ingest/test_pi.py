import json
import os
from pathlib import Path

from sqlalchemy import select

from charles.app.bootstrap import bootstrap
from charles.database.orm.tables.session import agent_session_table
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.service.ingest import pi
from charles.modules.sessions.service.ingest import processes
from tests.conftest import fake_ps
from tests.utils.transcripts import archived
from tests.utils.transcripts import noise

CWD = "/work/proj"
SID = "01a1ea97-f1a5-7110-804d-2e9df4ea48ba"


def line(kind: str, ts: str, **kw) -> str:
    return json.dumps({"type": kind, "id": "x", "timestamp": ts, **kw})


def message(ts: str, role: str, **kw) -> str:
    return line("message", ts, message={"role": role, "timestamp": 0, **kw})


def assistant(ts: str, stop: str, cost: float = 0.01, tokens: int = 100) -> str:
    usage = {"input": tokens, "output": 10, "cacheRead": 5, "cacheWrite": 1, "cost": {"total": cost}}
    return message(
        ts, "assistant", provider="openai-codex", model="gpt-6-sol", usage=usage, stopReason=stop, content=[]
    )


def transcript(pi_dir: Path, lines: list[str], *, cwd: str = CWD, sid: str = SID) -> Path:
    folder = pi_dir / "sessions" / pi.encode_cwd(cwd)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"2026-11-17T17-39-48-774Z_{sid}.jsonl"
    path.write_text("".join(f"{x}\n" for x in lines), encoding="utf-8")
    return path


def session(database, sid: str = SID) -> AgentSession:
    with database.session() as db:
        row = db.scalar(select(AgentSession).where(AgentSession.cli == "pi", AgentSession.external_id == sid))
        assert row is not None
        db.expunge(row)
        return row


BASE = [
    line("session", "2026-11-17T17:39:48.774Z", cwd=CWD, version=3),
    line("session_info", "2026-11-17T17:39:48.780Z", name="  "),  # a blank name names nothing
    line("session_info", "2026-11-17T17:39:48.790Z", name=" retro-1 "),
    line("model_change", "2026-11-17T17:39:48.793Z", provider="anthropic", modelId="claude-opus-5-5"),
    message("2026-11-17T17:40:00Z", "system", content="rules"),
    message("2026-11-17T17:40:01Z", "user", content=[{"type": "text", "text": "secret prompt"}]),
    assistant("2026-11-17T17:40:05Z", "toolUse"),
    message("2026-11-17T17:40:06Z", "toolResult", content=[]),
    assistant("2026-11-17T17:40:09Z", "stop", cost=0.02),
]


def test_names_and_folders():
    assert pi.session_id(Path(f"2026-11-17T17-39-48-774Z_{SID}.jsonl")) == SID
    assert pi.session_id(Path("plain.jsonl")) == "plain"
    assert pi.encode_cwd("/Users/lucas/Projects/lucas/charles") == "--Users-lucas-Projects-lucas-charles--"


def test_reads_usage_model_turns_and_status(database, settings):
    path = transcript(settings.pi_dir, BASE)
    assert pi.scan(database, settings.pi_dir, bootstrap(database)) == 1
    assert pi.scan(database, settings.pi_dir, bootstrap(database)) == 0  # unchanged: skipped
    row = session(database)
    assert (row.project_dir, row.model, row.status, row.title) == (CWD, "openai-codex/gpt-6-sol", "idle", "retro-1")
    assert (row.turns, row.requests, row.tokens_in, row.tokens_out, row.cache_read, row.cache_write) == (
        1,
        2,
        200,
        20,
        10,
        2,
    )
    assert round(row.cost, 4) == 0.03
    assert row.context_tokens == 100 + 5 + 1  # the last request: input, cache read, cache write
    assert row.source_path == str(path)
    assert "secret" not in json.dumps({c.name: str(getattr(row, c.name)) for c in agent_session_table.columns})

    with path.open("a", encoding="utf-8") as fh:  # the session goes on: only the new lines are read
        fh.write(message("2026-11-17T17:41:00Z", "user", content="next") + "\n")
        fh.write(assistant("2026-11-17T17:41:02Z", "error", cost=0.0, tokens=0) + "\n")
        fh.write('{"type": "message", "timestamp": "2026-11-17T17:41:03Z", "message": {"role": "assistant"')  # partial
    assert pi.scan(database, settings.pi_dir, bootstrap(database)) == 1
    row = session(database)
    assert (row.turns, row.requests, row.status) == (2, 3, "error")
    assert row.context_tokens == 0 + 5 + 1


def test_ignores_noise_and_rereads_a_shrunk_transcript(database, settings):
    noise = [
        "not json",
        '{"type": "message", broken',  # passes the prefilter, fails to parse
        '{"type": "message", "timestamp": 1794938011705, "message": {"role": "user", "content": "x"}}',  # not ISO
        '"session"',  # valid JSON, not an object
        '{"type": "message", "timestamp": "bad", "message": {"role": "user", "content": "x"}}',
        line("message", "2026-11-17T17:40:00Z", message="text"),
        line("model_change", "2026-11-17T17:40:00Z", provider="", modelId="bare-model"),
        line("model_change", "2026-11-17T17:40:00Z", provider="p", modelId=""),
        line("session", "nope"),
        message("2026-11-17T17:40:01Z", "user", content="   "),
        message("2026-11-17T17:40:01Z", "user", content=[{"type": "image"}]),
        message("2026-11-17T17:40:02Z", "assistant", stopReason="stop", usage={"input": 3, "cost": "free"}),
        message("2026-11-17T17:40:03Z", "assistant", stopReason="stop"),
        line("other", "2026-11-17T17:40:03Z"),
    ]
    path = transcript(settings.pi_dir, noise)
    pi.scan(database, settings.pi_dir, bootstrap(database))
    row = session(database)
    assert (row.turns, row.requests, row.tokens_in, row.model, row.cost) == (0, 1, 3, "bare-model", 0.0)
    path.write_text(BASE[0] + "\n", encoding="utf-8")  # rewritten shorter: counters start over
    os.utime(path, (1, 1))
    pi.scan(database, settings.pi_dir, bootstrap(database))
    row = session(database)
    assert (row.requests, row.tokens_in) == (0, 0)
    with database.session() as db:
        assert db.scalars(select(SessionUsageDaily)).all() == []


def test_unreadable_transcript_and_missing_folder(database, settings, monkeypatch):
    assert pi.scan(database, settings.pi_dir, bootstrap(database)) == 0  # no ~/.pi yet
    transcript(settings.pi_dir, BASE)

    def boom(_db, _path, _bus):
        raise OSError("gone")

    monkeypatch.setattr(pi, "ingest_file", boom)
    assert pi.scan(database, settings.pi_dir, bootstrap(database)) == 0


def test_live_sessions_follow_running_processes(database, settings, monkeypatch):
    transcript(settings.pi_dir, BASE)
    older = transcript(settings.pi_dir, BASE, sid="older")
    os.utime(older, (1, 1))
    pi.scan(database, settings.pi_dir, bootstrap(database))

    assert pi.scan_live(settings.pi_dir, bootstrap(database), {42: CWD, 7: "/elsewhere"}) == 1
    row = session(database)
    assert (row.online, row.pid, row.activity) == (True, 42, "online")
    assert not session(database, "older").online  # one process in that folder: only the newest session
    assert pi.scan_live(settings.pi_dir, bootstrap(database), {42: CWD}) == 0
    assert pi.scan_live(settings.pi_dir, bootstrap(database), {}) == 1  # the process ended
    assert (session(database).online, session(database).pid) == (False, None)

    monkeypatch.setattr(processes, "run", fake_ps)
    assert processes.running("pi") == {42: CWD}
    assert pi.scan_live(settings.pi_dir, bootstrap(database)) == 1
    assert session(database).online


def test_a_live_session_in_charles_terminal(database, settings, monkeypatch):
    monkeypatch.setattr(processes.tmux, "live_targets", lambda: {42: "charles-pi-1"})
    processes.mark_live(bootstrap(database), "pi", {"s1": processes.Live(pid=42)})
    processes.mark_live(bootstrap(database), "pi", {"s2": processes.Live(pid=43)}, {43: "charles-pi-2"})
    with database.session() as db:
        terminals = {s.external_id: (s.online, s.terminal) for s in db.scalars(select(AgentSession))}
    assert terminals == {"s1": (False, None), "s2": (True, "charles-pi-2")}


def test_a_transcript_rewritten_longer_is_read_again(database, settings):
    path = transcript(settings.pi_dir, BASE)
    pi.scan(database, settings.pi_dir, bootstrap(database))
    assert session(database).requests > 1
    transcript(settings.pi_dir, [json.dumps(noise(path.stat().st_size)), assistant("2026-11-17T17:42:00Z", "stop")])
    os.utime(path, (1, 1))
    pi.scan(database, settings.pi_dir, bootstrap(database))
    assert session(database).requests == 1  # the lines read before are gone, not counted twice


def test_the_transcript_is_archived_byte_for_byte(database, settings):
    path = transcript(settings.pi_dir, BASE)
    pi.scan(database, settings.pi_dir, bootstrap(database))
    assert archived(database, "pi", SID) == path.read_bytes()


def test_a_transcript_moved_to_another_folder_is_read_again(database, settings):
    old = transcript(settings.pi_dir, BASE)
    pi.scan(database, settings.pi_dir, bootstrap(database))
    before = session(database).requests
    old.unlink()
    path = transcript(settings.pi_dir, [*BASE, assistant("2026-11-17T17:42:00Z", "stop")], cwd="/work/other")
    pi.scan(database, settings.pi_dir, bootstrap(database))
    assert session(database).requests == before + 1
    assert archived(database, "pi", SID) == path.read_bytes()


def test_a_transcript_that_fails_is_logged_and_skipped(database, settings, monkeypatch, caplog):
    transcript(settings.pi_dir, BASE)

    def boom(_db, _path, _bus):
        raise ValueError("boom")

    monkeypatch.setattr(pi, "ingest_file", boom)
    assert pi.scan(database, settings.pi_dir, bootstrap(database)) == 0
    assert "cannot ingest" in caplog.text
