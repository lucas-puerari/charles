"""Builders for synthetic agent transcripts."""

import json
from pathlib import Path
from typing import Any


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
