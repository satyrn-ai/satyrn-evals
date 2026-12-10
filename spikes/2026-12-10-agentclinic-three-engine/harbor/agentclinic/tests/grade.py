"""Harbor verifier wrapper for the shared AgentClinic hidden grader."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import subprocess
from pathlib import Path

TESTS = Path("/tests")
LOGS = Path("/logs/verifier")
APP = Path("/app")


def snapshot_hashes() -> dict[str, str]:
    return {
        path.relative_to(APP).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(APP.rglob("*"))
        if path.is_file()
    }


def matches(relative: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(relative, pattern) for pattern in patterns)


def layout_report(pristine: dict[str, str]) -> dict:
    layout = json.loads((TESTS / "layout.json").read_text())
    current = snapshot_hashes()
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
    return {
        "created": created,
        "modified": modified,
        "out_of_layout": sorted(
            path for path in created + modified if not matches(path, allow)
        ),
    }


def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    expected = json.loads((TESTS / "expected.json").read_text())
    exit_codes = {}
    for index, node_id in enumerate(expected, start=1):
        mounted_id = node_id.replace("grader_tests/", "/tests/grader_tests/", 1)
        with (LOGS / f"grader-{index}.stdout.log").open("wb") as stdout, (
            LOGS / f"grader-{index}.stderr.log"
        ).open("wb") as stderr:
            try:
                completed = subprocess.run(
                    [
                        "uv", "run", "--frozen", "--no-sync", "python", "-m", "pytest",
                        "-q", "-p", "no:cacheprovider", mounted_id,
                    ],
                    cwd=APP,
                    env={
                        **os.environ,
                        "UV_PROJECT_ENVIRONMENT": "/opt/venv",
                        "PYTHONDONTWRITEBYTECODE": "1",
                    },
                    stdout=stdout,
                    stderr=stderr,
                    timeout=60,
                    check=False,
                )
                exit_codes[node_id] = completed.returncode
            except subprocess.TimeoutExpired:
                exit_codes[node_id] = 124
    checks = {
        node_id: {
            "status": "passed" if exit_codes.get(node_id) == 0 else "failed",
            "exit_code": exit_codes.get(node_id),
        }
        for node_id in expected
    }
    result = {
        "checks": checks,
        "all_passed": all(check["status"] == "passed" for check in checks.values()),
    }
    (LOGS / "checks.json").write_text(json.dumps(result, indent=2) + "\n")
    pristine = json.loads((TESTS / "pristine.json").read_text())
    (LOGS / "layout.json").write_text(json.dumps(layout_report(pristine), indent=2) + "\n")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["all_passed"] else 1)


if __name__ == "__main__":
    main()
