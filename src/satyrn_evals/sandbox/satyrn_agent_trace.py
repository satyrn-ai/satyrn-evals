"""Adapt satyrn-agent session events to the Pi trace event contract.

This is a spike prototype. The harness metrics read one JSON Lines trace with
Pi event types. satyrn-agent writes its own session events below DS4PY_HOME.
This module maps the two shapes so the rest of the harness can read a
satyrn-agent trial.

satyrn-agent does not record per-message token usage in these events, and one
model step is the closest counterpart of a Pi turn. The adapter therefore
reports token metrics as missing until satyrn-agent emits usage evidence.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.runtime.json import JsonValue


def _object(value: JsonValue) -> dict[str, JsonValue]:
    return value if isinstance(value, dict) else {}


def _string(value: JsonValue) -> str:
    return value if isinstance(value, str) else ""


def _newest_session_events(state_root: Path) -> Path | None:
    """Return the newest session event log below one satyrn-agent home."""
    candidates = tuple(state_root.glob("sessions/*/events.jsonl"))
    if not candidates:
        return None
    return max(candidates, key=lambda path: path.stat().st_mtime)


def _lines(events_path: Path) -> list[str]:
    """Return Pi trace lines for one satyrn-agent session event log."""
    lines: list[str] = []
    for raw in events_path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        try:
            loaded = cast("JsonValue", json.loads(raw))
        except json.JSONDecodeError:
            # A stopped process can leave a partial final line.
            continue
        record = _object(loaded)
        kind = _string(record.get("kind"))
        payload = _object(record.get("payload"))
        if kind == "run_start":
            lines.append(json.dumps({"type": "agent_start"}))
        elif kind == "model_step":
            lines.append(json.dumps({"type": "turn_end"}))
        elif kind == "FunctionToolCallEvent":
            part = _object(payload.get("part"))
            lines.append(
                json.dumps(
                    {
                        "type": "tool_execution_start",
                        "toolName": _string(part.get("tool_name")),
                    }
                )
            )
        elif kind == "FunctionToolResultEvent":
            part = _object(payload.get("part"))
            is_error = part.get("outcome") != "success"
            lines.append(
                json.dumps(
                    {
                        "type": "tool_execution_end",
                        "toolName": _string(part.get("tool_name")),
                        "isError": is_error,
                        "message": {"isError": is_error},
                    }
                )
            )
        elif kind == "before_compact":
            lines.append(json.dumps({"type": "compaction_start"}))
        elif kind == "compaction_finished" and payload.get("outcome") == "compacted":
            lines.append(json.dumps({"type": "compaction_end"}))
        elif kind == "run_end":
            lines.append(json.dumps({"type": "agent_end"}))
    return [f"{line}\n" for line in lines]


def write_satyrn_agent_trace(state_root: Path, destination: Path) -> bool:
    """Write the Pi trace for the newest satyrn-agent session, if one exists."""
    events_path = _newest_session_events(state_root)
    if events_path is None:
        return False
    content = "".join(_lines(events_path))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    return True
