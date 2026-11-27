"""Builders for synthetic agent transcripts."""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select

from charles.database.engine import Database
from charles.modules.sessions import views
from charles.modules.sessions.domain.model import AgentSession
from charles.modules.sessions.service import archive


def assistant(
    mid: str, ts: str, *, stop: str = "end_turn", model: str = "claude-opus-5-5", cache_read: int = 100
) -> dict[str, Any]:
    return {
        "type": "assistant",
        "timestamp": ts,
        "cwd": "/work/proj",
        "message": {
            "id": mid,
            "model": model,
            "stop_reason": stop,
            "usage": {
                "input_tokens": 1,
                "output_tokens": 10,
                "cache_read_input_tokens": cache_read,
                "cache_creation_input_tokens": 5,
            },
        },
    }


def prompt(ts: str, text: str = "do it") -> dict[str, Any]:
    return {"type": "user", "timestamp": ts, "cwd": "/work/proj", "message": {"role": "user", "content": text}}


def tool_result(ts: str) -> dict[str, Any]:
    return {
        "type": "user",
        "timestamp": ts,
        "message": {"role": "user", "content": [{"type": "tool_result", "content": "secret output"}]},
    }


def write_lines(path: Path, records: list[dict[str, Any]], *, mode: str = "w") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode, encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in records)


def noise(size: int) -> dict[str, Any]:
    """A record every reader skips, exactly ``size`` bytes once written as a line: it hides a rewrite behind one size."""
    return {"type": "noise", "pad": "x" * (size - len(json.dumps({"type": "noise", "pad": ""})) - 1)}


def archived(database: Database, cli: str, external_id: str) -> bytes | None:
    """The bytes Charles archived of a session's transcript, uncompressed; ``None`` when it archived nothing."""
    with database.session() as db:
        session = db.scalar(select(AgentSession).filter_by(cli=cli, external_id=external_id))
        kept = None if session is None else views.transcript(db, session.id)
        return None if kept is None else archive.unpack(kept.chunks)
