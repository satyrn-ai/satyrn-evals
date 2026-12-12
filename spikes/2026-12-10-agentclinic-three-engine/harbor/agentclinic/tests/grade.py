"""Compatibility wrapper for the canonical hidden AgentClinic grader."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from verifier_common import build_check_results
from verifier_common import layout_report as shared_layout_report

TESTS = Path(__file__).resolve().parent
LOGS = TESTS.parent / "logs/verifier"
APP = TESTS.parent / "app"


def layout_report(pristine: dict[str, str]) -> dict:
    layout = json.loads((TESTS / "layout.json").read_text())
    return shared_layout_report(APP, pristine, layout)


def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    expected = json.loads((TESTS / "expected.json").read_text())
    exit_codes = {}
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for index, node_id in enumerate(expected, start=1):
        mounted_id = node_id.replace("grader_tests/", "../tests/grader_tests/", 1)
        with (LOGS / f"grader-{index}.stdout.log").open("wb") as stdout, (
            LOGS / f"grader-{index}.stderr.log"
        ).open("wb") as stderr:
            try:
                completed = subprocess.run(
                    [
                        sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        mounted_id,
                    ],
                    cwd=APP,
                    env=environment,
                    stdout=stdout,
                    stderr=stderr,
                    timeout=60,
                    check=False,
                )
                exit_codes[node_id] = completed.returncode
            except subprocess.TimeoutExpired:
                exit_codes[node_id] = 124
    checks = build_check_results(expected, exit_codes)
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
