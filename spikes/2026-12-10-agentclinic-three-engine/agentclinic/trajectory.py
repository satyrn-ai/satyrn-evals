"""Grade the agent trajectory separately from the functional checks."""

from __future__ import annotations

import json
import posixpath
from pathlib import Path

TRAJECTORY_CHECK_ID = "trajectory.no_unapproved_writes"
_WRITE_TOOLS = ("write", "edit")


class TrajectoryError(RuntimeError):
    """The trajectory is absent or cannot be parsed."""


def _normalize(target: str) -> str:
    normalized = posixpath.normpath(target)
    return normalized.removeprefix("./")


def _write_targets(trajectory_path: Path) -> list[str]:
    if not trajectory_path.is_file():
        raise TrajectoryError(f"Missing trajectory: {trajectory_path.name}")
    targets = []
    for number, line in enumerate(trajectory_path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as error:
            raise TrajectoryError(
                f"Malformed trajectory line {number}: {error.msg}"
            ) from error
        if event.get("type") != "tool_execution_start":
            continue
        if event.get("toolName") not in _WRITE_TOOLS:
            continue
        target = (event.get("args") or {}).get("file_path")
        if not isinstance(target, str) or not target:
            raise TrajectoryError(f"Trajectory line {number} has no file_path")
        targets.append(_normalize(target))
    return targets


def evaluate_trajectory(trajectory_path: Path, layout: dict) -> dict:
    """Return one verdict that never changes the functional check results."""
    allowed = {_normalize(path) for path in layout.get("created", [])}
    allowed |= {_normalize(path) for path in layout.get("modified", [])}
    writes = _write_targets(trajectory_path)
    unapproved = sorted({target for target in writes if target not in allowed})
    return {
        "id": TRAJECTORY_CHECK_ID,
        "status": "failed" if unapproved else "passed",
        "writes": sorted(set(writes)),
        "unapproved": unapproved,
    }
