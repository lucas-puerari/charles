import json
import os
from pathlib import Path

import pytest
from sqlalchemy import select
import zstandard

from charles.app.bootstrap import bootstrap
from charles.integrations.agent_cli.context import Price
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.service.ingest import codex
from charles.modules.sessions.service.ingest import processes
from tests.utils.transcripts import archived
from tests.utils.transcripts import noise

CWD = "/work/proj"
SID = "01a21ca0-7527-7df2-971f-a7be937efae8"
OTHER = "01a21c9c-f9a3-7143-bde8-3b92c0053d13"


def line(kind: str, ts: str, payload: dict) -> str:
    return json.dumps({"timestamp": ts, "ordinal": 0, "type": kind, "payload": payload})


def event(ts: str, kind: str, **kw) -> str:
    return line("event_msg", ts, {"type": kind, **kw})


def usage(sent: int, cached: int, out: int) -> dict:
    return {"input_tokens": sent, "cached_input_tokens": cached, "output_tokens": out}


def tokens(ts: str, total: dict, last: dict) -> str:
    return event(ts, "token_count", info={"total_token_usage": total, "last_token_usage": last})


def meta_line(cwd: str = CWD, source: object = "cli") -> str:
    return line("session_meta", "2026-11-27T10:50:07Z", {"id": SID, "cwd": cwd, "source": source})


BASE = [
    meta_line(),
    event("2026-11-27T10:50:08Z", "task_started"),
    line("turn_context", "2026-11-27T10:50:08Z", {"model": "gpt-6.2-sol", "cwd": CWD}),
    line("response_item", "2026-11-27T10:50:09Z", {"type": "message", "role": "user", "content": []}),
    tokens("2026-11-27T10:50:10Z", usage(100, 60, 5), usage(100, 60, 5)),
    tokens("2026-11-27T10:50:10Z", usage(100, 60, 5), usage(100, 60, 5)),  # the same report again
    tokens("2026-11-27T10:50:12Z", usage(250, 160, 9), usage(150, 100, 4)),
    event("2026-11-27T10:50:13Z", "task_complete"),
]


def rollout(codex_dir: Path, lines: list[str], *, sid: str = SID, day: str = "2026/11/27") -> Path:
    folder = codex_dir / "sessions" / day
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"rollout-2026-11-27T11-50-07-{sid}.jsonl"
    path.write_text("".join(f"{x}\n" for x in lines), encoding="utf-8")
    return path


def compress(path: Path, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(zstandard.ZstdCompressor().compress(path.read_bytes()))
    path.unlink()
    return target


def session(database, sid: str = SID) -> AgentSession:
    with database.session() as db:
        row = db.scalar(select(AgentSession).where(AgentSession.cli == "codex", AgentSession.external_id == sid))
        assert row is not None
        db.expunge(row)
        return row


def test_session_ids_from_rollout_names():
    assert codex.session_id(Path(f"rollout-2026-11-27T11-50-07-{SID}.jsonl")) == SID
    assert codex.session_id(Path(f"rollout-2026-11-27T11-50-07-{SID}.jsonl.zst")) == SID
    assert codex.session_id(Path("rollout-notes.jsonl")) is None


def test_reads_usage_model_turns_and_status(database, settings):
    path = rollout(settings.codex_dir, BASE)
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 1
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 0  # unchanged: skipped
    row = session(database)
    assert (row.project_dir, row.model, row.status, row.source_path) == (CWD, "gpt-6.2-sol", "idle", str(path))
    # input_tokens includes the cached part: 40 + 50 not cached, 60 + 100 read from cache; the repeat is not counted
    assert (row.turns, row.requests, row.tokens_in, row.cache_read, row.tokens_out) == (1, 2, 90, 160, 9)
    assert row.context_tokens == 150

    with path.open("a", encoding="utf-8") as fh:  # the session goes on: only the new lines are read
        fh.write(tokens("2026-11-27T10:50:12Z", usage(250, 160, 9), usage(150, 100, 4)) + "\n")  # a repeat, again
        fh.write(event("2026-11-27T10:51:00Z", "task_started") + "\n")
        fh.write(event("2026-11-27T10:51:01Z", "exec_approval_request") + "\n")
        fh.write('{"timestamp": "2026-11-27T10:51:02Z", "type": "event_msg", "payload": {"type": "task_')  # partial
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 1
    row = session(database)
    assert (row.turns, row.requests, row.status) == (2, 2, "waiting")


def test_titles_headless_runs_and_cost(database, settings):
    rollout(settings.codex_dir, [meta_line(source="exec"), *BASE[1:]])
    index = settings.codex_dir / "session_index.jsonl"
    index.write_text(
        "\n".join(
            [
                json.dumps({"id": SID, "thread_name": "Old name"}),
                "not json",
                json.dumps({"id": SID, "thread_name": " Fix the parser "}),
                json.dumps({"id": OTHER, "thread_name": " "}),
                json.dumps(["x"]),
            ]
        )
    )
    price = Price(input=1_000_000, output=100_000, cache_read=10_000)
    codex.scan(database, settings.codex_dir, bootstrap(database), {"gpt-6.2-sol": price})
    row = session(database)
    assert (row.title, row.headless) == ("Fix the parser", True)
    assert round(row.cost, 6) == round(90 + 9 * 0.1 + 160 * 0.01, 6)  # not cached, out, cached
    assert codex.titles(settings.codex_dir / "missing") == {}


def test_a_compressed_or_archived_rollout_carries_on(database, settings):
    path = rollout(settings.codex_dir, BASE[:5])
    codex.scan(database, settings.codex_dir, bootstrap(database))
    assert session(database).requests == 1
    full = rollout(settings.codex_dir, BASE)
    archived = compress(full, settings.codex_dir / "archived_sessions" / f"{full.name}.zst")
    assert not path.exists()
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 1
    row = session(database)
    assert (row.requests, row.tokens_in, row.status, row.source_path) == (2, 90, "idle", str(archived))
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 0


def test_the_rollout_is_archived_byte_for_byte_also_once_compressed(database, settings):
    path = rollout(settings.codex_dir, BASE[:5])
    codex.scan(database, settings.codex_dir, bootstrap(database))
    assert archived(database, "codex", SID) == path.read_bytes()
    full = rollout(settings.codex_dir, BASE)
    expected = full.read_bytes()
    compress(full, settings.codex_dir / "archived_sessions" / f"{full.name}.zst")
    codex.scan(database, settings.codex_dir, bootstrap(database))
    assert archived(database, "codex", SID) == expected


def test_a_rollout_that_shrank_is_read_again(database, settings):
    path = rollout(settings.codex_dir, BASE)
    codex.scan(database, settings.codex_dir, bootstrap(database))
    path.write_text(BASE[0] + "\n", encoding="utf-8")
    os.utime(path, (1, 1))
    codex.scan(database, settings.codex_dir, bootstrap(database))
    assert (session(database).requests, session(database).tokens_in) == (0, 0)


def test_a_rollout_rewritten_longer_is_read_again(database, settings):
    path = rollout(settings.codex_dir, BASE)
    codex.scan(database, settings.codex_dir, bootstrap(database))
    assert session(database).requests == 2
    path.write_text("\n".join([json.dumps(noise(path.stat().st_size)), *BASE]) + "\n", encoding="utf-8")
    os.utime(path, (1, 1))
    codex.scan(database, settings.codex_dir, bootstrap(database))
    assert session(database).requests == 2  # read again from the start: not 4


def test_a_long_line_is_read_whole(database, settings, monkeypatch):
    monkeypatch.setattr(codex, "CHUNK_BYTES", 64)
    rollout(settings.codex_dir, BASE)
    codex.scan(database, settings.codex_dir, bootstrap(database))
    assert session(database).requests == 2


def test_sessions_an_agent_spawned_and_other_files_are_left_out(database, settings, monkeypatch):
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 0  # no ~/.codex yet
    rollout(settings.codex_dir, [meta_line(source={"subagent": {"other": "guardian"}}), *BASE[1:]])
    (settings.codex_dir / "sessions" / "2026" / "11" / "27" / "rollout-notes.jsonl").write_text("{}\n")
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 0
    with database.session() as db:
        assert db.scalars(select(AgentSession)).all() == []

    rollout(settings.codex_dir, BASE, sid=OTHER)

    def boom(*_args):
        raise OSError("gone")

    monkeypatch.setattr(codex, "ingest_file", boom)
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 0


def test_a_rollout_that_vanishes_while_listed_is_skipped(settings, monkeypatch):
    path = rollout(settings.codex_dir, BASE)
    real = Path.stat

    def stat(self, **kw):
        if self == path:
            raise FileNotFoundError(self)
        return real(self, **kw)

    monkeypatch.setattr(Path, "stat", stat)
    assert codex.rollouts(settings.codex_dir) == {}


def test_the_newest_file_of_a_session_wins(settings):
    old = rollout(settings.codex_dir, BASE, day="2026/11/26")
    os.utime(old, (1, 1))
    new = rollout(settings.codex_dir, BASE)
    assert codex.rollouts(settings.codex_dir) == {SID: new}
    os.utime(new, (0, 0))
    assert codex.rollouts(settings.codex_dir) == {SID: old}


def test_a_question_waits_for_its_answer():
    delta, state = SessionDelta(), {}
    call = {"type": "function_call", "name": "request_user_input", "arguments": "{}", "call_id": "c1"}
    other = {"type": "function_call_output", "call_id": "c9", "output": "x"}
    answer = {"type": "function_call_output", "call_id": "c1", "output": "Production core"}
    for ts, item in (("2026-11-27T10:50:09Z", call), ("2026-11-27T10:50:10Z", other)):
        codex.fold_line(line("response_item", ts, item).encode(), delta, state)
    assert (delta.status, state["asking"]) == ("waiting", "c1")
    no_id = {"type": "function_call", "name": "request_user_input", "arguments": "{}"}
    codex.fold_line(line("response_item", "2026-11-27T10:50:11Z", no_id).encode(), delta, state)
    assert state["asking"] == "c1"  # a call without an id is not one to wait on
    codex.fold_line(line("response_item", "2026-11-27T10:51:00Z", answer).encode(), delta, state)
    assert (delta.status, "asking" in state) == ("running", False)
    codex.fold_line(line("response_item", "2026-11-27T10:51:01Z", {"type": "message"}).encode(), delta, state)
    assert delta.status == "running"  # no question: other items are not read


def test_noise_is_ignored():
    delta, state = SessionDelta(), {}
    for raw in [
        b"not json",
        b'{"type": "event_msg", broken',
        b'"event_msg"',
        b'{"type": "event_msg", "timestamp": "2026-11-27T10:50:08Z", "payload": "x"}',
        b'{"type": "event_msg", "timestamp": "bad", "payload": {"type": "task_started"}}',
        b'{"type": "event_msg", "timestamp": 5, "payload": {"type": "task_started"}}',
        line("session_meta", "2026-11-27T10:50:07Z", {"cwd": 5}).encode(),
        line("turn_context", "2026-11-27T10:50:08Z", {"model": ""}).encode(),
        event("2026-11-27T10:50:09Z", "token_count", info=None).encode(),
        event("2026-11-27T10:50:09Z", "token_count", info={"total_token_usage": 1}).encode(),
        event("2026-11-27T10:50:09Z", "other").encode(),
        tokens("2026-11-27T10:50:10Z", {"input_tokens": True}, {"input_tokens": 5, "cached_input_tokens": 9}).encode(),
    ]:
        codex.fold_line(raw, delta, state)
    assert (delta.project_dir, delta.model, delta.context_tokens) == (None, None, 5)
    assert [(u.requests, u.tokens_in, u.cache_read) for u in delta.daily.values()] == [(1, 0, 9)]
    codex.fold_line(event("2026-11-27T10:50:11Z", "error").encode(), delta, state)
    assert delta.status == "error"


def test_meta_and_compressed_reads(tmp_path):
    path = rollout(tmp_path, BASE)
    assert codex.meta(path) == codex.Meta(cwd=CWD, spawned=False)
    packed = compress(path, tmp_path / f"{path.name}.zst")
    assert codex.meta(packed) == codex.Meta(cwd=CWD, spawned=False)
    assert codex.read_bytes(packed).startswith(BASE[0].encode())
    empty = tmp_path / "empty.jsonl.zst"
    empty.write_bytes(zstandard.ZstdCompressor().compress(b""))
    assert codex.meta(empty) == codex.Meta(cwd=None, spawned=False)
    bad = tmp_path / "bad.jsonl.zst"
    bad.write_bytes(b"not zstd")
    assert codex.meta(bad) == codex.Meta(cwd=None, spawned=False)
    with pytest.raises(OSError, match="zstd"):
        codex.read_bytes(bad)
    other = tmp_path / "other.jsonl"
    other.write_text(line("event_msg", "2026-11-27T10:50:07Z", {"type": "task_started"}) + "\n")
    assert codex.meta(other) == codex.Meta(cwd=None, spawned=False)
    partial = tmp_path / "partial.jsonl"
    partial.write_text('{"type": "session_meta", "payload": {"cwd"')
    assert codex.meta(partial) == codex.Meta(cwd=None, spawned=False)
    partial.write_text(meta_line() + "\n")  # a failed read is not remembered
    assert codex.meta(partial) == codex.Meta(cwd=CWD, spawned=False)


def test_reading_from_past_the_end(tmp_path):
    path = rollout(tmp_path, BASE[:1])
    packed = compress(rollout(tmp_path, BASE[:1], sid=OTHER), tmp_path / "x" / f"rollout-a-{OTHER}.jsonl.zst")
    assert codex._read_from(path, 10**6)[0] == b""
    assert codex._read_from(packed, 10**6)[0] == b""
    assert codex._complete_lines(b"no line break", 0) == (b"", 0)


def fake_codex_ps(argv: list[str]) -> str:
    """Process table: 61 is a codex session in /work/proj, 62 Codex's own server in the same folder."""
    if argv[:2] == ["/bin/ps", "-axo"]:
        return " 61 /opt/codex/codex\n 62 /opt/codex/codex\n"
    if argv[:2] == ["/bin/ps", "-o"]:
        return " 61 /opt/codex/codex --approve-for-me -- hi\n 62 /opt/codex/codex app-server --listen unix://\n x\n"
    return {"61": "p61\nfcwd\nn/work/proj\n", "62": "p62\nfcwd\nn/work/proj\n"}.get(argv[3], "")


def test_live_sessions_follow_running_processes(database, settings, monkeypatch):
    rollout(settings.codex_dir, BASE)
    older = rollout(settings.codex_dir, BASE, sid=OTHER)
    os.utime(older, (1, 1))
    rollout(settings.codex_dir, [meta_line(source={"subagent": "review"})], sid="01a21ca0-7527-7df2-971f-a7be937efae9")
    codex.scan(database, settings.codex_dir, bootstrap(database))

    assert codex.scan_live(settings.codex_dir, bootstrap(database), {42: CWD, 7: "/elsewhere"}) == 1
    assert (session(database).online, session(database).pid) == (True, 42)
    assert not session(database, OTHER).online  # one process in that folder: only the newest session
    assert codex.scan_live(settings.codex_dir, bootstrap(database), {}) == 1  # the process ended
    assert not session(database).online

    monkeypatch.setattr(processes, "run", fake_codex_ps)
    monkeypatch.setattr(codex, "run", fake_codex_ps)
    assert codex.sessions_only({}) == {}
    assert codex.scan_live(settings.codex_dir, bootstrap(database)) == 1  # the server is not a second session
    assert (session(database).pid, session(database, OTHER).online) == (61, False)


def test_a_rollout_that_fails_is_logged_and_skipped(database, settings, monkeypatch, caplog):
    rollout(settings.codex_dir, BASE)

    def boom(*_args):
        raise ValueError("boom")

    monkeypatch.setattr(codex, "ingest_file", boom)
    assert codex.scan(database, settings.codex_dir, bootstrap(database)) == 0
    assert "cannot ingest" in caplog.text
