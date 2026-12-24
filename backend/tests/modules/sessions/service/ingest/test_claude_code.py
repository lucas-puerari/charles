from collections import deque
import json
import os
import pathlib

from sqlalchemy import select

from charles.app import worker
from charles.app.bootstrap import bootstrap
from charles.app.worker import Worker
from charles.integrations.agent_cli.context import Price
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.domain.model import IngestCursor
from charles.modules.sessions.domain.model import SessionDelta
from charles.modules.sessions.domain.model import SessionUsageDaily
from charles.modules.sessions.service.ingest import claude_code
from charles.modules.sessions.service.ingest.claude_code import Record
from charles.modules.sessions.service.ingest.claude_code import parse_line
from tests.conftest import add_session
from tests.conftest import fake_detector
from tests.conftest import fake_factory
from tests.utils.transcripts import archived
from tests.utils.transcripts import assistant
from tests.utils.transcripts import noise
from tests.utils.transcripts import prompt
from tests.utils.transcripts import tool_result
from tests.utils.transcripts import write_lines

T1 = "2026-11-10T09:00:00Z"
T2 = "2026-11-10T09:01:00Z"
T3 = "2026-11-10T09:02:00Z"


def line(obj) -> bytes:
    return json.dumps(obj).encode()


class TestParseLine:
    def test_irrelevant_types_are_skipped_without_parsing(self):
        assert parse_line(b'{"type":"mode","mode":"x"}') is None

    def test_invalid_json_and_non_objects(self):
        assert parse_line(b'{"type":"assistant", broken') is None
        assert parse_line(b'["user"]') is None
        assert parse_line(b'"\\"type\\":\\"user\\""') is None

    def test_title(self):
        assert parse_line(line({"type": "ai-title", "aiTitle": "Fix login"})) == Record("title", title="Fix login")
        assert parse_line(line({"type": "ai-title", "aiTitle": ""})) is None

    def test_assistant(self):
        rec = parse_line(line(assistant("m1", T1)))
        assert rec is not None
        assert rec.kind == "request"
        assert rec.message_id == "m1"
        assert rec.model == "claude-opus-5-5"
        assert rec.cwd == "/work/proj"
        assert rec.ts is not None

    def test_assistant_synthetic_model_and_bad_values(self):
        obj = assistant("m1", "not-a-date", model="<synthetic>")
        obj["message"]["usage"] = "nope"
        obj["cwd"] = 3
        rec = parse_line(line(obj))
        assert rec is not None
        assert rec.model is None
        assert rec.usage is None
        assert rec.ts is None
        assert rec.cwd is None

    def test_assistant_falls_back_to_request_id(self):
        obj = assistant("m1", T1)
        del obj["message"]["id"]
        obj["requestId"] = "req_1"
        rec = parse_line(line(obj))
        assert rec is not None
        assert rec.message_id == "req_1"

    def test_timestamp_not_a_string(self):
        obj = prompt(T1)
        obj["timestamp"] = 12
        rec = parse_line(line(obj))
        assert rec is not None
        assert rec.ts is None

    def test_prompt_vs_tool_result_vs_meta(self):
        assert parse_line(line(prompt(T1))).kind == "prompt"
        assert parse_line(line(tool_result(T1))).kind == "activity"
        meta = prompt(T1)
        meta["isMeta"] = True
        assert parse_line(line(meta)).kind == "activity"
        blocks = prompt(T1)
        blocks["message"]["content"] = [{"type": "text", "text": "hi"}]
        assert parse_line(line(blocks)).kind == "prompt"
        empty = prompt(T1, "  ")
        assert parse_line(line(empty)).kind == "activity"
        odd = prompt(T1)
        odd["message"] = {"content": 3}
        assert parse_line(line(odd)).kind == "activity"
        no_message = prompt(T1)
        no_message["message"] = "x"
        assert parse_line(line(no_message)).kind == "activity"

    def test_assistant_without_message_is_ignored(self):
        assert parse_line(line({"type": "assistant", "message": "x"})) is None


class TestFold:
    def test_dedupes_repeated_usage_and_tracks_status(self):
        recs = [
            parse_line(line(r))
            for r in (
                prompt(T1),
                assistant("m1", T2, stop="tool_use"),
                assistant("m1", T2, stop="tool_use"),
                assistant("m2", T3),
            )
        ]
        delta = SessionDelta()
        recent: deque[str] = deque(maxlen=10)
        claude_code.fold(recs, delta, recent)
        (usage,) = delta.daily.values()
        assert usage.requests == 2
        assert usage.turns == 1
        assert usage.cache_read == 200
        assert delta.status == "idle"
        assert delta.project_dir == "/work/proj"
        assert delta.context_tokens == 1 + 100 + 5  # the last request: input, cache read, cache write

    def test_a_priced_model_costs_its_tokens(self):
        recs = [parse_line(line(assistant("m1", T2))), parse_line(line(assistant("m2", T3, model="other")))]
        delta = SessionDelta()
        price = Price(input=1_000_000, output=100_000, cache_read=10_000, cache_write=1_000)
        claude_code.fold(recs, delta, deque(), {"claude-opus-5-5": price})
        (usage,) = delta.daily.values()
        assert usage.cost == 1 + 10 * 0.1 + 100 * 0.01 + 5 * 0.001  # the unpriced model adds nothing

    def test_a_subagent_request_does_not_fill_the_context(self):
        side = assistant("m2", T3, cache_read=9000) | {"isSidechain": True}
        recs = [parse_line(line(r)) for r in (assistant("m1", T2, cache_read=50), side)]
        delta = SessionDelta()
        claude_code.fold(recs, delta, deque(maxlen=10))
        assert recs[1].sidechain
        assert delta.context_tokens == 1 + 50 + 5
        assert delta.daily[next(iter(delta.daily))].requests == 2  # its usage still counts

    def test_records_without_timestamp_or_usage(self):
        no_ts = Record("request", ts=None, cwd="/a")
        no_usage = parse_line(line(assistant("m9", T1)))
        assert no_usage is not None
        no_usage = Record("request", ts=no_usage.ts, message_id=None, usage=None, stop_reason=None)
        delta = SessionDelta()
        claude_code.fold([no_ts, no_usage, Record("title", title="T")], delta, deque())
        assert delta.project_dir == "/a"
        assert delta.title == "T"
        assert delta.daily == {}

    def test_activity_only_moves_last_seen(self):
        rec = parse_line(line(tool_result(T3)))
        delta = SessionDelta()
        claude_code.fold([rec], delta, deque())
        assert delta.last_event_at is not None
        assert delta.status is None

    def test_older_status_is_ignored(self):
        newer, older = parse_line(line(prompt(T3))), parse_line(line(assistant("m", T1)))
        delta = SessionDelta()
        claude_code.fold([newer, older], delta, deque())
        assert delta.status == "running"

    def test_request_without_message_id_is_counted(self):
        rec = Record("request", ts=parse_line(line(prompt(T1))).ts, usage={"output_tokens": 3})
        delta = SessionDelta()
        claude_code.fold([rec, rec], delta, deque())
        (usage,) = delta.daily.values()
        assert usage.requests == 2


class TestScan:
    def test_multiple_transcripts_build_bus_once(self, database, settings, monkeypatch):
        calls = []

        def counting_factory(db):
            calls.append(db)
            return bootstrap(db)

        monkeypatch.setattr(worker, "bootstrap", counting_factory)
        for sid in ("one", "two", "three"):
            write_lines(settings.claude_dir / "projects" / "p" / f"{sid}.jsonl", [prompt(T1)])
        Worker(settings, database, fake_factory, fake_detector).slow_step()
        with database.session() as db:
            assert len(db.scalars(select(AgentSession)).all()) == 3
        assert calls == [database]

    def test_missing_dir(self, database, tmp_path):
        assert claude_code.scan(database, tmp_path / "nope", bootstrap(database)) == 0

    def test_headless_entrypoint_is_sticky(self, database, settings):
        path = settings.claude_dir / "projects" / "-work-proj" / "sdk.jsonl"
        headless = prompt(T1)
        headless["entrypoint"] = "sdk-cli"
        write_lines(path, [headless])
        interactive = settings.claude_dir / "projects" / "-work-proj" / "cli.jsonl"
        write_lines(interactive, [{**prompt(T1), "entrypoint": "cli"}, assistant("m1", T2)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        write_lines(path, [assistant("m2", T2)], mode="a")  # no marker on later lines
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        with database.session() as db:
            rows = {r.external_id: r.headless for r in db.scalars(select(AgentSession)).all()}
        assert rows == {"sdk": True, "cli": False}

    def test_incremental_partial_line_and_rescan(self, database, settings):
        path = settings.claude_dir / "projects" / "-work-proj" / "sess-1.jsonl"
        write_lines(path, [prompt(T1), assistant("m1", T2, stop="tool_use"), assistant("m1", T2, stop="tool_use")])
        with path.open("a") as fh:
            fh.write('{"type":"assistant","partial')  # still being written
        assert claude_code.scan(database, settings.claude_dir, bootstrap(database)) == 1
        assert claude_code.scan(database, settings.claude_dir, bootstrap(database)) == 0
        with database.session() as db:
            row = db.scalar(select(AgentSession))
            assert row.external_id == "sess-1"
            assert row.requests == 1
            assert row.status == "running"

        # finish the partial line and append another request
        with path.open("a") as fh:
            fh.write('"}\n')
        write_lines(path, [assistant("m2", T3), {"type": "ai-title", "aiTitle": "Refactor"}], mode="a")
        assert claude_code.scan(database, settings.claude_dir, bootstrap(database)) == 1
        with database.session() as db:
            row = db.scalar(select(AgentSession))
            assert row.requests == 2
            assert row.cache_read == 200
            assert row.title == "Refactor"
            assert row.status == "idle"
            assert row.turns == 1

    def test_plugin_status_wins_over_transcript(self, database, settings):
        path = settings.claude_dir / "projects" / "p" / "sess-9.jsonl"
        add_session(database, cli="claude", external_id="sess-9", status="waiting", online=True, pid=77)
        write_lines(path, [prompt(T1), assistant("m1", T2)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        with database.session() as db:
            row = db.scalar(select(AgentSession))
            assert row.status == "waiting"
            assert row.requests == 1

    def test_shrunk_file_is_reread(self, database, settings):
        path = settings.claude_dir / "projects" / "p" / "s.jsonl"
        write_lines(path, [assistant("m1", T1), assistant("m2", T2), assistant("m3", T3)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        write_lines(path, [assistant("x1", T1)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        with database.session() as db:
            row = db.scalar(select(AgentSession))
            assert row.requests == 1
            assert len(db.scalars(select(SessionUsageDaily)).all()) == 1

    def test_rewritten_and_grown_file_is_reread(self, database, settings):
        path = settings.claude_dir / "projects" / "p" / "s.jsonl"
        write_lines(path, [assistant("m1", T1), assistant("m2", T2)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        write_lines(path, [noise(path.stat().st_size), assistant("x1", T3)])  # as many bytes as were read, then more
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        with database.session() as db:
            assert db.scalar(select(AgentSession)).requests == 1  # not 3: the first two lines are gone

    def test_a_transcript_moved_to_another_folder_is_reread(self, database, settings):
        projects = settings.claude_dir / "projects"
        here, there = projects / "p" / "s.jsonl", projects / "q" / "s.jsonl"
        there.parent.mkdir(parents=True)
        write_lines(here, [assistant("m1", T1)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        for source, target, message in ((here, there, "m2"), (there, here, "m3")):  # and back, to a known path
            source.rename(target)
            write_lines(target, [assistant(message, T2)], mode="a")
            claude_code.scan(database, settings.claude_dir, bootstrap(database))
            assert archived(database, "claude", "s") == target.read_bytes()
        with database.session() as db:
            row = db.scalar(select(AgentSession))
            assert (row.requests, row.source_path) == (3, str(here))  # each request counted once
            assert sum(d.requests for d in db.scalars(select(SessionUsageDaily))) == 3

    def test_a_file_that_fails_does_not_stop_the_others(self, database, settings, monkeypatch, caplog):
        folder = settings.claude_dir / "projects" / "p"
        for name in ("bad", "good"):
            write_lines(folder / f"{name}.jsonl", [assistant(name, T1)])
        os.utime(folder / "bad.jsonl", (1, 1))  # the oldest is read first
        ingest = claude_code.ingest_file

        def fail_on_bad(database, path, bus, prices=None):
            if path.stem == "bad":
                raise ValueError("boom")
            return ingest(database, path, bus, prices)

        monkeypatch.setattr(claude_code, "ingest_file", fail_on_bad)
        assert claude_code.scan(database, settings.claude_dir, bootstrap(database)) == 1
        assert "bad.jsonl" in caplog.text
        with database.session() as db:
            assert [s.external_id for s in db.scalars(select(AgentSession))] == ["good"]

    def test_a_cursor_without_fingerprint_carries_on(self, database, settings):
        path = settings.claude_dir / "projects" / "p" / "s.jsonl"
        write_lines(path, [assistant("m1", T1)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        with database.session() as db:
            cursor = db.get(IngestCursor, ("claude", str(path)))
            cursor.state = {"recent_ids": cursor.state["recent_ids"]}  # written before fingerprints
            db.commit()
        write_lines(path, [assistant("m1", T1), assistant("m2", T2)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        with database.session() as db:
            assert db.scalar(select(AgentSession)).requests == 2

    def test_the_transcript_is_archived_byte_for_byte(self, database, settings):
        path = settings.claude_dir / "projects" / "p" / "s.jsonl"
        write_lines(path, [assistant("m1", T1)])
        with path.open("ab") as fh:  # a raw carriage return inside a line, and a line still being written
            fh.write(b'{"type": "user", "note": "a\rb"}\n{"type": "assist')
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        whole = path.read_bytes()
        assert archived(database, "claude", "s") == whole[: whole.rindex(b"\n") + 1]
        with path.open("ab") as fh:
            fh.write(b'ant"}\n')
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        assert archived(database, "claude", "s") == path.read_bytes()
        write_lines(path, [assistant("x1", T2)])  # rewritten shorter: the archive starts over
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        assert archived(database, "claude", "s") == path.read_bytes()

    def test_large_file_is_read_in_chunks(self, database, settings, monkeypatch):
        monkeypatch.setattr(claude_code, "CHUNK_BYTES", 600)
        path = settings.claude_dir / "projects" / "p" / "s.jsonl"
        write_lines(path, [assistant(f"m{i}", T1) for i in range(10)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        with database.session() as db:
            assert db.scalar(select(AgentSession)).requests == 10

    def test_line_longer_than_chunk_does_not_loop(self, database, settings, monkeypatch):
        monkeypatch.setattr(claude_code, "CHUNK_BYTES", 10)
        path = settings.claude_dir / "projects" / "p" / "s.jsonl"
        write_lines(path, [assistant("m1", T1)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))

    def test_unreadable_file_is_skipped(self, database, settings):
        path = settings.claude_dir / "projects" / "p" / "s.jsonl"
        write_lines(path, [assistant("m1", T1)])
        pathlib.Path(path).chmod(0)
        try:
            assert claude_code.scan(database, settings.claude_dir, bootstrap(database)) == 0
        finally:
            pathlib.Path(path).chmod(0o600)
