"""Pure grading rules shared by custom, Pydantic, and Harbor verifiers."""

from __future__ import annotations

import fnmatch
import hashlib
from pathlib import Path


def snapshot_hashes(workspace: Path) -> dict[str, str]:
    return {
        path.relative_to(workspace).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    }


def matches(relative: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(relative, pattern) for pattern in patterns)


def layout_report(workspace: Path, pristine: dict[str, str], layout: dict) -> dict:
    current = snapshot_hashes(workspace)
    ignore = layout.get("ignore", [])
    allow = layout.get("allow", [])
    created = sorted(
        path for path in current.keys() - pristine.keys() if not matches(path, ignore)
    )
    modified = sorted(
        path
        for path in current.keys() & pristine.keys()
        if current[path] != pristine[path] and not matches(path, ignore)
    )
    outside = sorted(path for path in created + modified if not matches(path, allow))
    return {"created": created, "modified": modified, "out_of_layout": outside}


def build_check_results(
    expected: list[str], exit_codes: dict[str, int | None]
) -> dict[str, dict]:
    return {
        node_id: {
            "status": "passed" if exit_codes.get(node_id) == 0 else "failed",
            "exit_code": exit_codes.get(node_id),
        }
        for node_id in expected
    }
