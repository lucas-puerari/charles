"""Conversations read on demand from each CLI's own files."""

from datetime import UTC
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import pytest
from sqlalchemy import select

from charles.app.bootstrap import bootstrap
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.service.ingest import claude_code
from charles.modules.sessions.service.ingest import conversation
from charles.modules.sessions.service.ingest.conversation import MAX_TEXT
from charles.modules.sessions.service.ingest.conversation import Entry
from charles.modules.sessions.service.ingest.conversation import UnavailableError
from charles.modules.sessions.service.ingest.conversation import parse_claude
from charles.modules.sessions.service.ingest.conversation import parse_pi
from charles.modules.sessions.service.ingest.conversation import read_opencode
from tests.conftest import add_session

T1 = "2026-11-10T09:00:00Z"
T2 = "2026-11-10T09:01:00Z"


def jsonl(path: Path, records: list[object], tail: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records) + tail, encoding="utf-8")
    return path


def raw(records: list[object]) -> list[bytes]:
    return [json.dumps(r).encode() for r in records]


def claude_line(kind: str, content: object, *, mid: str | None = None, ts: str = T1, **kw) -> dict:
    message: dict = {"role": kind, "content": content}
    if mid:
        message["id"] = mid
    return {"type": kind, "timestamp": ts, "message": message, **kw}


CLAUDE = [
    {"type": "ai-title", "aiTitle": "x"},
    claude_line("user", "fix the bug"),
    claude_line("assistant", [{"type": "thinking", "thinking": "hmm", "signature": "s"}], mid="m1"),
    claude_line("assistant", [{"type": "thinking", "thinking": "hmm", "signature": "s"}], mid="m1"),  # repeated
    claude_line("assistant", [{"type": "text", "text": "Looking."}], mid="m1"),
    claude_line("assistant", [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}], mid="m1"),
    claude_line("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "a.py", "is_error": False}], ts=T2),
    claude_line("assistant", [{"type": "server_tool_use", "id": "t2", "name": "web_search", "input": {}}], mid="m2"),
    claude_line(
        "user",
        [{"type": "tool_result", "tool_use_id": "t2", "content": [{"type": "text", "text": "r"}, {"type": "image"}]}],
    ),
    claude_line("user", [{"type": "tool_result", "tool_use_id": "zz", "content": "boom", "is_error": True}]),
    claude_line("assistant", [{"type": "advisor_tool_result", "tool_use_id": "t3", "content": {}}], mid="m3"),
    claude_line("user", "side", isSidechain=True),
    claude_line("user", "meta", isMeta=True),
    claude_line("assistant", [{"type": "thinking", "thinking": "", "signature": "s"}, "junk"], mid="m4"),
    claude_line("user", 3),
    {"type": "user", "message": "x"},
    ["not", "a", "dict"],
]


class TestClaude:
    def test_all_block_kinds_in_order_without_duplicates(self):
        entries = parse_claude([*raw(CLAUDE), b"{broken"])
        assert [(e.kind, e.text, e.tool, e.is_error) for e in entries] == [
            ("user", "fix the bug", None, False),
            ("thinking", "hmm", None, False),
            ("assistant", "Looking.", None, False),
            ("tool_call", '{"command":"ls"}', "Bash", False),
            ("tool_result", "a.py", "Bash", False),
            ("tool_call", "{}", "web_search", False),
            ("tool_result", "r", "web_search", False),
            ("tool_result", "boom", None, True),
        ]
        assert entries[0].ts == datetime(2026, 11, 10, 9, tzinfo=UTC)
        assert entries[4].ts == datetime(2026, 11, 10, 9, 1, tzinfo=UTC)

    def test_seen_uses_fixed_size_digests_and_skips_duplicates(self):
        parser = conversation._ClaudeParser()
        block = {"type": "text", "text": "large" * 1000}
        first = claude_line("assistant", [block], mid="m1")
        other = claude_line("assistant", [block], mid="m2")
        assert len(parser.feed(raw([first, first, other]))) == 2
        assert {mid for mid, _ in parser.seen} == {"m1", "m2"}
        assert all(isinstance(digest, bytes) and len(digest) == 16 for _, digest in parser.seen)
        assert parser.clone().feed(raw([first])) == []

    def test_same_block_under_another_message_is_kept(self):
        line = claude_line("assistant", [{"type": "text", "text": "ok"}], mid="a")
        again = claude_line("assistant", [{"type": "text", "text": "ok"}], mid="b")
        assert len(parse_claude(raw([line, line, again]))) == 2

    def test_bad_timestamp_and_nameless_tool(self):
        (call,) = parse_claude(raw([claude_line("assistant", [{"type": "tool_use", "id": "t"}], ts="nope")]))
        assert call.ts is None
        (numeric,) = parse_claude(raw([claude_line("user", "hi", ts=12)]))
        assert numeric.ts is None
        assert call.tool is None
        assert call.text == "null"

    def test_text_is_capped(self):
        (entry,) = parse_claude(raw([claude_line("user", "x" * (MAX_TEXT + 5))]))
        assert entry.truncated
        assert len(entry.text) == MAX_TEXT
        (short,) = parse_claude(raw([claude_line("user", "x" * MAX_TEXT)]))
        assert not short.truncated


def pi_line(ts: str, role: str, **kw) -> dict:
    return {"type": "message", "timestamp": ts, "message": {"role": role, "timestamp": 0, **kw}}


PI = [
    {"type": "session", "timestamp": T1, "cwd": "/w"},
    pi_line(T1, "system", content="rules"),
    pi_line(T1, "user", content=[{"type": "text", "text": "do it"}]),
    pi_line(
        T2,
        "assistant",
        content=[
            {"type": "thinking", "thinking": "plan"},
            {"type": "text", "text": "ok"},
            {"type": "toolCall", "id": "c1", "name": "bash", "arguments": {"cmd": "ls"}},
            {"type": "toolCall", "id": "c2", "arguments": {}},
            {"type": "image"},
        ],
    ),
    pi_line(T2, "toolResult", toolCallId="c1", toolName="bash", isError=False, content=[{"type": "text", "text": "a"}]),
    pi_line(T2, "toolResult", toolCallId="c1", isError=True, content=[{"type": "text", "text": "e"}]),
    pi_line(T2, "toolResult", toolCallId="c9", content=None),
    pi_line(T2, "bashExecution", content="x"),
    {"type": "message", "message": "x"},
    {"type": "model_change"},
]


def test_pi_entries():
    entries = parse_pi([*raw(PI), b"[1]", b"{bad"])
    assert [(e.kind, e.text, e.tool, e.is_error) for e in entries] == [
        ("system", "rules", None, False),
        ("user", "do it", None, False),
        ("thinking", "plan", None, False),
        ("assistant", "ok", None, False),
        ("tool_call", '{"cmd":"ls"}', "bash", False),
        ("tool_call", "{}", None, False),
        ("tool_result", "a", "bash", False),
        ("tool_result", "e", "bash", True),
        ("tool_result", "", None, False),
    ]
    assert entries[0].ts == datetime(2026, 11, 10, 9, tzinfo=UTC)


MS = 1_794_000_000_000
OPENCODE_SCHEMA = """
CREATE TABLE session (id TEXT PRIMARY KEY, time_updated INTEGER);
INSERT INTO session VALUES ('s1', 0), ('s2', 0);
CREATE TABLE message (id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT);
CREATE TABLE part (
  id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT
);
"""


def make_opencode(path: Path) -> Path:
    messages = [
        ("m2", "s1", MS + 10, {"role": "assistant"}),
        ("m1", "s1", MS, {"role": "user"}),
        ("m3", "s2", MS, {"role": "user"}),
        ("m4", "s1", MS + 20, "not json"),
    ]
    parts = [
        ("p1", "m1", "s1", MS, {"type": "text", "text": "hello"}),
        ("p0", "m1", "s1", MS + 1, {"type": "text", "text": "file body", "synthetic": True}),
        ("p2", "m2", "s1", MS + 11, {"type": "step-start"}),
        ("p3", "m2", "s1", MS + 12, {"type": "reasoning", "text": "think"}),
        (
            "p4",
            "m2",
            "s1",
            MS + 13,
            {"type": "tool", "tool": "bash", "state": {"status": "completed", "input": {"c": 1}, "output": "out"}},
        ),
        (
            "p5",
            "m2",
            "s1",
            MS + 14,
            {"type": "tool", "tool": "read", "state": {"status": "error", "input": {}, "error": "nope"}},
        ),
        ("p6", "m2", "s1", MS + 15, {"type": "tool", "tool": "edit", "state": {"status": "running", "input": {}}}),
        ("p7", "m2", "s1", MS + 16, {"type": "tool", "state": "odd"}),
        ("p8", "m2", "s1", MS + 17, {"type": "text", "text": "done"}),
        ("p9", "m3", "s2", MS, {"type": "text", "text": "other session"}),
        ("pa", "m4", "s1", MS + 21, {"type": "text", "text": "after"}),
        ("pb", "m4", "s1", MS + 22, "not json"),
    ]
    conn = sqlite3.connect(path)
    conn.executescript(OPENCODE_SCHEMA)
    conn.executemany(
        "INSERT INTO message VALUES (?,?,?,?,?)",
        [(i, s, t, t, d if isinstance(d, str) else json.dumps(d)) for i, s, t, d in messages],
    )
    conn.executemany(
        "INSERT INTO part VALUES (?,?,?,?,?,?)",
        [(i, m, s, t, t, d if isinstance(d, str) else json.dumps(d)) for i, m, s, t, d in parts],
    )
    conn.commit()
    conn.close()
    return path


def test_opencode_entries(tmp_path):
    entries = read_opencode(make_opencode(tmp_path / "oc.db"), "s1")
    assert [(e.kind, e.text, e.tool, e.is_error) for e in entries] == [
        ("user", "hello", None, False),
        ("thinking", "think", None, False),
        ("tool_call", '{"c":1}', "bash", False),
        ("tool_result", "out", "bash", False),
        ("tool_call", "{}", "read", False),
        ("tool_result", "nope", "read", True),
        ("tool_call", "{}", "edit", False),
        ("tool_call", "null", None, False),
        ("assistant", "done", None, False),
        ("assistant", "after", None, False),
    ]
    assert entries[0].ts == datetime.fromtimestamp(MS / 1000, tz=UTC)
    assert conversation.opencode_entries([("{}", '{"type": "text", "text": "x"}', None)])[0].ts is None


def test_opencode_unavailable(tmp_path):
    with pytest.raises(UnavailableError, match="not found"):
        read_opencode(tmp_path / "none.db", "s1")
    bad = tmp_path / "bad.db"
    bad.write_text("not sqlite")
    with pytest.raises(UnavailableError, match="not readable"):
        read_opencode(bad, "s1")


def test_read_caches_by_mtime_and_size(tmp_path):
    conversation._parsed.cache_clear()
    path = jsonl(tmp_path / "s.jsonl", [claude_line("user", "one")])
    first = conversation.read("claude", str(path), "s", tmp_path / "oc.db")
    assert conversation.read("claude", str(path), "s", tmp_path / "oc.db") is first
    jsonl(path, [claude_line("user", "one"), claude_line("user", "two")])
    assert len(conversation.read("claude", str(path), "s", tmp_path / "oc.db")) == 2


@pytest.mark.parametrize("cli", ["claude", "pi"])
def test_incremental_tool_result_and_partial_line(tmp_path, monkeypatch, cli):
    conversation._parsed.cache_clear()
    path = tmp_path / f"{cli}.jsonl"
    if cli == "claude":
        call = claude_line("assistant", [{"type": "tool_use", "id": "t", "name": "Bash", "input": {}}], mid="m")
        duplicate = call
        result = claude_line("user", [{"type": "tool_result", "tool_use_id": "t", "content": "done"}])
        parser_type = conversation._ClaudeParser
    else:
        call = pi_line(T1, "assistant", content=[{"type": "toolCall", "id": "t", "name": "bash", "arguments": {}}])
        duplicate = pi_line(T1, "user", content="next")
        result = pi_line(T2, "toolResult", toolCallId="t", content="done")
        parser_type = conversation._PiParser
    jsonl(path, [call])
    fed: list[bytes] = []
    original = parser_type.feed

    def spy(self, lines):
        captured = list(lines)
        fed.extend(captured)
        return original(self, captured)

    monkeypatch.setattr(parser_type, "feed", spy)
    db = tmp_path / "db"
    first = conversation.read(cli, str(path), "s", db)
    assert conversation.read(cli, str(path), "s", db) is first
    assert len(fed) == 1
    with path.open("ab") as fh:
        fh.write((json.dumps(duplicate) + "\n" + json.dumps(result)[:-2]).encode())
    partial = conversation.read(cli, str(path), "s", db)
    assert len(fed) == 2
    assert partial == tuple(original(parser_type(), raw([call, duplicate])))
    with path.open("ab") as fh:
        fh.write((json.dumps(result)[-2:] + "\n").encode())
    final = conversation.read(cli, str(path), "s", db)
    assert len(fed) == 3
    assert final == tuple(original(parser_type(), raw([call, duplicate, result])))
    assert final[-1].tool == ("Bash" if cli == "claude" else "bash")


@pytest.mark.parametrize("cli", ["claude", "pi"])
def test_complete_tail_is_visible_but_not_committed(tmp_path, cli):
    conversation._parsed.cache_clear()
    path = tmp_path / "session.jsonl"
    line = (
        (lambda text: claude_line("user", text, mid="m"))
        if cli == "claude"
        else (lambda text: pi_line(T1, "user", content=text))
    )
    first, tail = line("first"), line("tail")
    jsonl(path, [first], tail=json.dumps(tail))
    db = tmp_path / "db"
    assert [e.text for e in conversation.read(cli, str(path), "s", db)] == ["first", "tail"]
    snapshot = conversation._parsed[cli, str(path)]
    assert [e.text for e in snapshot.entries] == ["first"]
    assert snapshot.offset == len(json.dumps(first).encode()) + 1
    assert [e.text for e in conversation.read(cli, str(path), "s", db)] == ["first", "tail"]
    with path.open("ab") as fh:
        fh.write(("\n" + json.dumps(line("last"))).encode())
    assert [e.text for e in conversation.read(cli, str(path), "s", db)] == ["first", "tail", "last"]
    with path.open("ab") as fh:
        fh.write(b"\n")
    assert [e.text for e in conversation.read(cli, str(path), "s", db)] == ["first", "tail", "last"]


@pytest.mark.parametrize("cli", ["claude", "pi"])
def test_rewritten_in_place_larger_reparses(tmp_path, cli):
    conversation._parsed.cache_clear()
    path = tmp_path / "session.jsonl"
    line = (
        (lambda text: claude_line("user", text, mid="m"))
        if cli == "claude"
        else (lambda text: pi_line(T1, "user", content=text))
    )
    db = tmp_path / "db"
    jsonl(path, [line("old")])
    assert [e.text for e in conversation.read(cli, str(path), "s", db)] == ["old"]
    inode = path.stat().st_ino
    jsonl(path, [line("new"), line("second")])
    assert path.stat().st_ino == inode
    assert [e.text for e in conversation.read(cli, str(path), "s", db)] == ["new", "second"]


@pytest.mark.parametrize("cli", ["claude", "pi"])
def test_reparse_shrunk_and_replaced(tmp_path, monkeypatch, cli):
    conversation._parsed.cache_clear()
    path = tmp_path / "session.jsonl"
    line = (
        (lambda text: claude_line("user", text))
        if cli == "claude"
        else (lambda text: pi_line(T1, "user", content=text))
    )
    parser_type = conversation._ClaudeParser if cli == "claude" else conversation._PiParser
    fed: list[int] = []
    original = parser_type.feed

    def spy(self, lines):
        captured = list(lines)
        fed.append(len(captured))
        return original(self, captured)

    monkeypatch.setattr(parser_type, "feed", spy)
    jsonl(path, [line("one"), line("two")])
    db = tmp_path / "db"
    assert len(conversation.read(cli, str(path), "s", db)) == 2
    jsonl(path, [line("x")])
    assert [e.text for e in conversation.read(cli, str(path), "s", db)] == ["x"]
    replacement = jsonl(tmp_path / "replacement", [line("new"), line("again")])
    replacement.replace(path)
    assert [e.text for e in conversation.read(cli, str(path), "s", db)] == ["new", "again"]
    assert fed == [2, 1, 2]


def test_cache_eviction_and_concurrent_refresh(tmp_path, monkeypatch):
    conversation._parsed.cache_clear()
    db = tmp_path / "db"
    paths = [jsonl(tmp_path / f"{i}.jsonl", [claude_line("user", str(i))]) for i in range(conversation.CACHE_SIZE + 1)]
    for path in paths:
        conversation.read("claude", str(path), "s", db)
    assert len(conversation._parsed) == conversation.CACHE_SIZE
    assert ("claude", str(paths[0])) not in conversation._parsed

    path = paths[0]
    original = conversation._load_snapshot
    raced = False

    def interleaved(cli, source, previous):
        nonlocal raced
        if not raced:
            raced = True
            conversation.read(cli, source, "s", db)
        return original(cli, source, previous)

    monkeypatch.setattr(conversation, "_load_snapshot", interleaved)
    result = conversation.read("claude", str(path), "s", db)
    assert result is conversation.read("claude", str(path), "s", db)
    assert raced


def test_read_unavailable(tmp_path, monkeypatch):
    with pytest.raises(UnavailableError, match="no transcript"):
        conversation.read("pi", None, "s", tmp_path / "oc.db")
    with pytest.raises(UnavailableError, match="not found"):
        conversation.read("pi", str(tmp_path / "gone.jsonl"), "s", tmp_path / "oc.db")
    with pytest.raises(UnavailableError, match="not supported"):
        conversation.read("gemini", None, "s", tmp_path / "oc.db")
    path = jsonl(tmp_path / "locked.jsonl", [])

    def denied(*_a, **_k):
        raise PermissionError("denied")

    conversation._parsed.cache_clear()
    monkeypatch.setattr(Path, "open", denied)
    with pytest.raises(UnavailableError, match="not readable"):
        conversation.read("pi", str(path), "s", tmp_path / "oc.db")


class TestApi:
    @pytest.mark.parametrize("cli", ["claude", "pi"])
    def test_transcript_tail_updates_while_session_is_open(self, cli, client, database, tmp_path):
        first = claude_line("user", "one") if cli == "claude" else pi_line(T1, "user", content="one")
        second = claude_line("assistant", "two", ts=T2) if cli == "claude" else pi_line(T2, "assistant", content="two")
        path = jsonl(tmp_path / f"{cli}.jsonl", [first])
        sid = add_session(database, cli=cli, source_path=str(path), online=True)
        url = f"/api/sessions/{sid}/conversation"
        assert [e["text"] for e in client.get(url).json()["items"]] == ["one"]
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(second) + "\n")
        page = client.get(url + "?offset=1").json()
        assert page["total"] == 2
        assert [e["text"] for e in page["items"]] == ["two"]

    def test_a_conversation_outlives_its_transcript(self, client, database, settings):
        path = settings.claude_dir / "projects" / "p" / "gone.jsonl"
        jsonl(path, [claude_line("user", "untitled ask"), claude_line("assistant", "answer", ts=T2)])
        claude_code.scan(database, settings.claude_dir, bootstrap(database))
        sid = session_id(database, "claude", "gone")
        with database.session() as db:
            db.get(AgentSession, sid).origin = "charles-run"  # one the console shows
            db.commit()
        path.unlink()  # the CLI deleted it, as Claude Code does after 30 days
        page = client.get(f"/api/sessions/{sid}/conversation").json()
        assert (page["available"], [e["text"] for e in page["items"]]) == (True, ["untitled ask", "answer"])
        assert client.get(f"/api/sessions/{sid}").json()["first_prompt"] == "untitled ask"

    def test_opencode_tool_result_updates_without_new_part(self, client, database, settings):
        make_opencode(settings.opencode_db)
        sid = add_session(database, cli="opencode", external_id="s1", online=True)
        url = f"/api/sessions/{sid}/conversation"
        before = client.get(url).json()["items"]
        assert any(e["kind"] == "tool_call" and e["tool"] == "edit" for e in before)
        assert not any(e["kind"] == "tool_result" and e["tool"] == "edit" for e in before)
        with sqlite3.connect(settings.opencode_db) as conn:
            conn.execute(
                "UPDATE part SET data = ? WHERE id = 'p6'",
                (
                    json.dumps(
                        {
                            "type": "tool",
                            "tool": "edit",
                            "state": {"status": "completed", "input": {}, "output": "saved"},
                        }
                    ),
                ),
            )
        after = client.get(url).json()["items"]
        assert len(after) == len(before) + 1
        assert any(e["kind"] == "tool_result" and e["tool"] == "edit" and e["text"] == "saved" for e in after)
        with sqlite3.connect(settings.opencode_db) as conn:
            conn.execute(
                "UPDATE part SET data = ? WHERE id = 'p6'",
                (
                    json.dumps(
                        {
                            "type": "tool",
                            "tool": "edit",
                            "state": {"status": "completed", "input": {}, "output": "saved again"},
                        }
                    ),
                ),
            )
        updated = client.get(url).json()["items"]
        assert len(updated) == len(after)
        assert any(e["kind"] == "tool_result" and e["text"] == "saved again" for e in updated)

    def test_claude_paging(self, client, database, tmp_path):
        records = [claude_line("user", f"q{i}") for i in range(5)]
        path = jsonl(tmp_path / "c.jsonl", records, tail='{"type":"user","partial')
        sid = add_session(database, cli="claude", source_path=str(path))
        page = client.get(f"/api/sessions/{sid}/conversation?offset=1&limit=2").json()
        assert page["total"] == 5
        assert page["available"]
        assert page["reason"] is None
        assert [e["text"] for e in page["items"]] == ["q1", "q2"]
        assert page["items"][0] == {
            "kind": "user",
            "ts": "2026-11-10T09:00:00Z",
            "text": "q1",
            "tool": None,
            "is_error": False,
            "truncated": False,
        }
        assert client.get(f"/api/sessions/{sid}/conversation").json()["total"] == 5
        assert client.get(f"/api/sessions/{sid}/conversation?offset=9").json()["items"] == []

    def test_pi_and_opencode(self, client, database, settings, tmp_path):
        path = jsonl(tmp_path / "p.jsonl", PI)
        pi_id = add_session(database, cli="pi", source_path=str(path))
        assert client.get(f"/api/sessions/{pi_id}/conversation").json()["total"] == 9
        make_opencode(settings.opencode_db)
        oc_id = add_session(database, cli="opencode", external_id="s1")
        page = client.get(f"/api/sessions/{oc_id}/conversation").json()
        assert page["total"] == 10
        assert page["items"][0]["ts"].endswith("Z")

    def test_disabled_cli_is_not_read(self, client, database, settings, tmp_path):
        path = jsonl(tmp_path / "p.jsonl", PI)
        sid = add_session(database, cli="pi", source_path=str(path))
        client.put("/api/runs/clis/pi", json={"enabled": False})
        page = client.get(f"/api/sessions/{sid}/conversation").json()
        assert page == {"items": [], "total": 0, "available": False, "reason": "pi is turned off in Charles"}
        assert client.get(f"/api/sessions/{sid}").json()["first_prompt"] is None

    def test_unavailable_and_unknown(self, client, database, tmp_path):
        sid = add_session(database, cli="claude", source_path=str(tmp_path / "gone.jsonl"))
        r = client.get(f"/api/sessions/{sid}/conversation")
        assert r.status_code == 200
        assert r.json() == {"items": [], "total": 0, "available": False, "reason": "transcript not found"}
        other = add_session(database, cli="gemini", external_id="x")
        assert (
            client.get(f"/api/sessions/{other}/conversation").json()["reason"]
            == "conversation not supported for gemini"
        )
        assert client.get("/api/sessions/999/conversation").status_code == 404

    def test_limits_are_validated(self, client, database):
        sid = add_session(database)
        assert client.get(f"/api/sessions/{sid}/conversation?limit=0").status_code == 422
        assert client.get(f"/api/sessions/{sid}/conversation?limit=501").status_code == 422
        assert client.get(f"/api/sessions/{sid}/conversation?offset=-1").status_code == 422


def test_entry_defaults():
    assert Entry("user", None, "x") == conversation.make_entry("user", None, "x")


class TestFirstPrompt:
    @pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse] - the module-level cache spans tests
    def _fresh(self):
        conversation.first_prompts_clear()
        yield
        conversation.first_prompts_clear()

    def test_claude_skips_commands_and_meta_and_keeps_one_line(self, tmp_path):
        path = jsonl(
            tmp_path / "c.jsonl",
            [
                {"type": "ai-title", "aiTitle": "x"},
                claude_line("user", "<command-name>/clear</command-name> <command-args></command-args>"),
                claude_line("user", "<local-command-stdout></local-command-stdout>"),
                claude_line("user", "meta", isMeta=True),
                claude_line("user", [{"type": "tool_result", "tool_use_id": "t", "content": "x"}]),
                claude_line("user", "  fix the\n  login   bug  "),
                claude_line("user", "later"),
            ],
        )
        assert conversation.first_prompt("claude", str(path), "s", tmp_path / "oc.db") == "fix the login bug"

    def test_claude_skips_what_the_cli_wraps_and_unwraps_a_paste(self, tmp_path):
        def first(*texts):
            conversation.first_prompts_clear()
            path = jsonl(tmp_path / "w.jsonl", [claude_line("user", t) for t in texts])
            return conversation.first_prompt("claude", str(path), "s", tmp_path / "oc.db")

        assert (
            first(
                "<task-notification><status>completed</status></task-notification>",
                "<bash-input>gcloud auth login</bash-input>",
                "<bash-stdout>ok</bash-stdout><bash-stderr></bash-stderr>",
                "This session is being continued from a previous conversation that ran out of context.",
                '<pasted_content id="c0b9">Enza: <system-reminder>x</system-reminder>is the twin down?</pasted_content id="c0b9">',
            )
            == "Enza: is the twin down?"
        )
        summary = "This session is being continued from a previous conversation. <system-reminder>y</system-reminder>"
        assert first(f'<pasted_content id="3fa2">{summary}</pasted_content id="3fa2">', "fix it") == "fix it"

    def test_pi_and_cap(self, tmp_path):
        long = "word " * 60
        path = jsonl(
            tmp_path / "p.jsonl", [PI[0], PI[1], pi_line(T1, "user", content=[{"type": "text", "text": long}])]
        )
        prompt = conversation.first_prompt("pi", str(path), "s", tmp_path / "oc.db")
        assert prompt is not None
        assert len(prompt) == conversation.FIRST_PROMPT_MAX
        assert prompt.endswith("…")

    def test_opencode_skips_synthetic_parts(self, tmp_path):
        db = make_opencode(tmp_path / "oc.db")
        assert conversation.first_prompt("opencode", None, "s1", db) == "hello"
        assert conversation.first_prompt("opencode", None, "nope", db) is None
        with sqlite3.connect(db) as conn:
            conn.execute("INSERT INTO session VALUES ('s9', 0)")
            conn.execute("INSERT INTO message VALUES ('m9', 's9', ?, ?, ?)", (MS, MS, json.dumps({"role": "user"})))
            parts = [
                ("q1", {"type": "file", "url": "a.py"}),
                ("q2", {"type": "text", "text": "<command-name>/init</command-name>"}),
                ("q3", {"type": "text", "text": "typed"}),
            ]
            conn.executemany(
                "INSERT INTO part VALUES (?, 'm9', 's9', ?, ?, ?)",
                [(pid, MS + i, MS + i, json.dumps(data)) for i, (pid, data) in enumerate(parts)],
            )
        assert conversation.first_prompt("opencode", None, "s9", db) == "typed"
        assert conversation.first_prompt("opencode", None, "s1", tmp_path / "missing.db") is None
        bad = tmp_path / "bad.db"
        bad.write_text("not sqlite", encoding="utf-8")
        assert conversation.first_prompt("opencode", None, "s1", bad) is None

    def test_none_when_nothing_to_read(self, tmp_path):
        oc = tmp_path / "oc.db"
        assert conversation.first_prompt("pi", None, "s", oc) is None
        assert conversation.first_prompt("pi", str(tmp_path / "gone.jsonl"), "s", oc) is None
        assert conversation.first_prompt("gemini", "x", "s", oc) is None
        only_assistant = jsonl(tmp_path / "a.jsonl", [claude_line("assistant", "hi", mid="m")])
        assert conversation.first_prompt("claude", str(only_assistant), "s", oc) is None

    def test_scan_stops_at_its_budget(self, tmp_path, monkeypatch):
        monkeypatch.setattr(conversation, "FIRST_PROMPT_SCAN", 200)
        filler = [claude_line("assistant", "x" * 100, mid=f"m{i}") for i in range(5)]
        path = jsonl(tmp_path / "c.jsonl", [*filler, claude_line("user", "too late")])
        assert conversation.first_prompt("claude", str(path), "s", tmp_path / "oc.db") is None

    def test_found_is_kept_and_missing_is_rescanned_only_once_the_file_changes(self, tmp_path, monkeypatch):
        path = jsonl(tmp_path / "c.jsonl", [claude_line("assistant", "hi", mid="m")])
        scans: list[str] = []
        real = conversation._scan_transcript

        def counting(cli: str, p: str) -> str | None:
            scans.append(p)
            return real(cli, p)

        monkeypatch.setattr(conversation, "_scan_transcript", counting)
        oc = tmp_path / "oc.db"
        assert conversation.first_prompt("claude", str(path), "s", oc) is None
        assert conversation.first_prompt("claude", str(path), "s", oc) is None
        assert len(scans) == 1  # unchanged file: not read again
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(claude_line("user", "now")) + "\n")
        assert conversation.first_prompt("claude", str(path), "s", oc) == "now"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(claude_line("user", "more")) + "\n")
        assert conversation.first_prompt("claude", str(path), "s", oc) == "now"
        assert len(scans) == 2  # found once: never read again

    def test_cache_is_bounded(self, tmp_path, monkeypatch):
        monkeypatch.setattr(conversation, "FIRST_PROMPT_CACHE", 1)
        a = jsonl(tmp_path / "a.jsonl", [claude_line("user", "a")])
        b = jsonl(tmp_path / "b.jsonl", [claude_line("user", "b")])
        oc = tmp_path / "oc.db"
        assert conversation.first_prompt("claude", str(a), "s", oc) == "a"
        assert conversation.first_prompt("claude", str(b), "s", oc) == "b"
        assert list(conversation._first_prompts) == [("claude", str(b))]

    def test_api_names_only_untitled_sessions(self, client, database, tmp_path):
        path = jsonl(tmp_path / "p.jsonl", PI)
        untitled = add_session(database, cli="pi", external_id="u", source_path=str(path))
        add_session(database, cli="pi", external_id="t", source_path=str(path), title="Named")
        items = {s["external_id"]: s for s in client.get("/api/sessions").json()["items"]}
        assert items["u"]["first_prompt"] == "do it"
        assert items["t"]["first_prompt"] is None
        assert items["t"]["title"] == "Named"
        assert client.get(f"/api/sessions/{untitled}").json()["first_prompt"] == "do it"


def codex_line(kind: str, payload: dict, ts: str = T1) -> dict:
    return {"timestamp": ts, "type": kind, "payload": payload}


def codex_item(payload: dict, ts: str = T1) -> dict:
    return codex_line("response_item", payload, ts)


def codex_typed(text: str, ts: str = T1) -> dict:
    item = {"type": "UserMessage", "content": [{"type": "text", "text": text}, {"type": "image"}]}
    return codex_line("event_msg", {"type": "item_completed", "item": item}, ts)


CODEX = [
    codex_line("session_meta", {"cwd": "/w"}),
    codex_item(
        {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>"}]}
    ),
    codex_typed("<environment_context>\n  <cwd>/w</cwd>"),  # added by codex, not typed
    codex_typed("fix the bug"),
    codex_line("event_msg", {"type": "user_message", "message": "an older rollout"}),
    codex_item({"type": "reasoning", "summary": [{"type": "summary_text", "text": "Plan"}, {"text": ""}, 3]}),
    codex_item({"type": "reasoning", "summary": None, "encrypted_content": "x"}),
    codex_item({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Looking."}]}),
    codex_item({"type": "function_call", "name": "exec_command", "arguments": '{"cmd": "ls"}', "call_id": "c1"}),
    codex_item({"type": "function_call_output", "call_id": "c1", "output": "a.py"}),
    codex_item({"type": "function_call", "name": "", "arguments": "not json", "call_id": "c2"}),
    codex_item({"type": "function_call_output", "call_id": "c2", "output": [{"type": "input_text", "text": "x"}, {}]}),
    codex_item({"type": "function_call", "name": "update_plan", "arguments": {"plan": []}, "call_id": "c3"}),
    codex_item({"type": "function_call_output", "call_id": "c3", "output": {"content": "done"}}),
    codex_item({"type": "custom_tool_call", "name": "apply_patch", "input": "*** Begin Patch", "call_id": "c4"}),
    codex_item({"type": "custom_tool_call_output", "call_id": "c4", "output": {"ok": True}}),
    codex_item({"type": "local_shell_call", "action": {"command": ["ls"]}}),
    codex_item({"type": "web_search_call", "action": {"query": "q"}}),
    codex_item({"type": "message", "role": "developer", "content": []}),
    codex_item({"type": "compaction"}),
    codex_line("event_msg", {"type": "item_completed", "item": "x"}),
    codex_line("event_msg", {"type": "task_complete"}),
    codex_line("world_state", "x"),  # type: ignore[arg-type]
]


def test_codex_entries():
    entries = conversation.parse_codex(raw(CODEX))
    assert [(e.kind, e.tool, e.text) for e in entries] == [
        ("user", None, "fix the bug"),
        ("user", None, "an older rollout"),
        ("thinking", None, "Plan"),
        ("assistant", None, "Looking."),
        ("tool_call", "exec_command", '{"cmd":"ls"}'),
        ("tool_result", "exec_command", "a.py"),
        ("tool_call", None, "not json"),
        ("tool_result", None, "x"),
        ("tool_call", "update_plan", '{"plan":[]}'),
        ("tool_result", "update_plan", "done"),
        ("tool_call", "apply_patch", "*** Begin Patch"),
        ("tool_result", "apply_patch", '{"ok":true}'),
        ("tool_call", "shell", '{"command":["ls"]}'),
        ("tool_call", "web_search", '{"query":"q"}'),
    ]
    assert entries[0].ts == datetime(2026, 11, 10, 9, 0, tzinfo=UTC)


def test_codex_reads_plain_and_compressed_rollouts(tmp_path):
    import zstandard

    path = jsonl(tmp_path / "rollout.jsonl", CODEX)
    oc = tmp_path / "oc.db"
    assert [e.kind for e in conversation.read("codex", str(path), "s", oc)][:2] == ["user", "user"]
    assert conversation.first_prompt("codex", str(path), "s", oc) == "fix the bug"
    with path.open("a", encoding="utf-8") as fh:  # the session goes on: read from where it was
        fh.write(json.dumps(codex_typed("next", T2)) + "\n")
    assert conversation.read("codex", str(path), "s", oc)[-1].text == "next"
    packed = tmp_path / "rollout.jsonl.zst"
    packed.write_bytes(zstandard.ZstdCompressor().compress(path.read_bytes()))
    entries = conversation.read("codex", str(packed), "s", oc)
    assert len(entries) == 15
    assert conversation.read("codex", str(packed), "s", oc) is entries  # unchanged: from the cache
    assert conversation.first_prompt("codex", str(packed), "s", oc) == "fix the bug"
    bad = tmp_path / "bad.jsonl.zst"
    bad.write_bytes(b"not zstd")
    with pytest.raises(UnavailableError, match="not readable"):
        conversation.read("codex", str(bad), "s", oc)
    assert conversation.first_prompt("codex", str(bad), "s", oc) is None


def test_read_uncached_parses_now_and_leaves_the_cache_alone(tmp_path, settings):
    import zstandard

    path = jsonl(tmp_path / "rollout.jsonl", CODEX)
    oc = tmp_path / "oc.db"
    entries = conversation.read_uncached("codex", str(path), "s", oc)
    assert len(entries) == 14
    assert conversation.read_uncached("codex", str(path), "s", oc) is not entries
    with pytest.raises(UnavailableError, match="transcript not found"):
        conversation.read_uncached("claude", str(tmp_path / "gone.jsonl"), "s", oc)
    bad = tmp_path / "bad.jsonl.zst"
    bad.write_bytes(b"not zstd")
    with pytest.raises(UnavailableError, match="not readable"):
        conversation.read_uncached("codex", str(bad), "s", oc)
    packed = tmp_path / "rollout.jsonl.zst"
    packed.write_bytes(zstandard.ZstdCompressor().compress(path.read_bytes()))
    assert len(conversation.read_uncached("codex", str(packed), "s", oc)) == 14
    with pytest.raises(UnavailableError, match="no transcript recorded"):
        conversation.read_uncached("pi", None, "s", oc)
    with pytest.raises(UnavailableError, match="not supported"):
        conversation.read_uncached("gemini", str(path), "s", oc)
    make_opencode(settings.opencode_db)
    assert conversation.read_uncached("opencode", None, "s1", settings.opencode_db)[0].text == "hello"


class TestArchived:
    CLAUDE = (
        json.dumps({"type": "user", "message": {"role": "user", "content": "first a\rb"}}).encode()
        + b"\n"
        + json.dumps({"type": "user", "message": {"role": "user", "content": "second"}}).encode()
        + b"\n"
    )

    def test_a_gone_transcript_is_read_from_the_archive(self, tmp_path):
        gone = str(tmp_path / "gone.jsonl")
        for read in (conversation.read, conversation.read_uncached):
            entries = read("claude", gone, "a", tmp_path / "oc.db", lambda: self.CLAUDE)
            assert [e.text for e in entries] == ["first a\rb", "second"]  # a carriage return is not a line break
            with pytest.raises(UnavailableError, match="transcript not found"):
                read("claude", gone, "a", tmp_path / "oc.db", lambda: None)
            with pytest.raises(UnavailableError, match="transcript not found"):
                read("claude", gone, "a", tmp_path / "oc.db")

    def test_an_opencode_session_gone_from_opencode_is_read_from_the_archive(self, tmp_path):
        db = make_opencode(tmp_path / "oc.db")
        snapshot = b"\n".join([
            json.dumps({"role": "user", "part": json.dumps({"type": "text", "text": "hi"}), "time": MS}).encode(),
            json.dumps({"role": "assistant", "part": json.dumps({"type": "text", "text": "yo"}), "time": MS}).encode(),
            b"not json",
            json.dumps({"role": "user", "part": {"not": "a string"}}).encode(),
        ])  # fmt: skip
        entries = conversation.read("opencode", None, "gone", db, lambda: snapshot)
        assert [(e.kind, e.text) for e in entries] == [("user", "hi"), ("assistant", "yo")]
        assert conversation.read("opencode", None, "s1", db, lambda: snapshot)[0].text == "hello"  # opencode first
        with pytest.raises(UnavailableError, match="opencode session not found"):
            conversation.read("opencode", None, "gone", db)
        assert conversation.read_uncached("opencode", None, "gone", tmp_path / "none.db", lambda: snapshot)

    def test_an_unsupported_cli_has_no_archive_to_read(self, tmp_path):
        with pytest.raises(UnavailableError, match="not supported for gemini"):
            conversation.from_archive("gemini", b"")

    def test_first_prompt_from_the_archive(self, tmp_path):
        gone, oc = str(tmp_path / "gone.jsonl"), tmp_path / "oc.db"
        assert conversation.first_prompt("claude", gone, "a", oc, lambda: self.CLAUDE) == "first a b"
        assert conversation.first_prompt("claude", None, "a", oc, lambda: self.CLAUDE) == "first a b"
        assert conversation.first_prompt("claude", gone, "a", oc, lambda: None) is None
        assert conversation.first_prompt("claude", gone, "a", oc) is None
        typed = json.dumps({"role": "user", "part": json.dumps({"type": "text", "text": "typed"}), "time": 1})
        synthetic = json.dumps({"role": "user", "part": json.dumps({"type": "text", "text": "x", "synthetic": True})})
        snapshot = f"{synthetic}\n{typed}\n".encode()
        assert conversation.first_prompt("opencode", None, "s", oc, lambda: snapshot) == "typed"  # no opencode db
        db = make_opencode(oc)
        assert conversation.first_prompt("opencode", None, "gone", db, lambda: snapshot) == "typed"
        assert conversation.first_prompt("opencode", None, "gone", db) is None


def session_id(database, cli: str, external_id: str) -> int:
    with database.session() as db:
        return db.scalar(select(AgentSession.id).filter_by(cli=cli, external_id=external_id))
