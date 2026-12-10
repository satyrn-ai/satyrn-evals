"""Run hidden AgentClinic checks and report workspace layout changes."""

from __future__ import annotations

import json
from pathlib import Path

from agentclinic.sandbox import docker_command, run_command
from agentclinic.task import SUITE, expected_ids
from agentclinic.verifier_common import build_check_results, snapshot_hashes
from agentclinic.verifier_common import layout_report as shared_layout_report


def layout_report(workspace: Path, pristine: dict[str, str]) -> dict:
    layout = json.loads((SUITE / "layout.json").read_text())
    return shared_layout_report(workspace, pristine, layout)


def grader_command(workspace: Path, node_id: str) -> list[str]:
    mounted_id = node_id.replace("grader_tests/", "/grader_tests/", 1)
    return docker_command(
        workspace,
        [
            "uv", "run", "--frozen", "--no-sync", "python", "-m", "pytest",
            "-q", "-p", "no:cacheprovider", mounted_id,
        ],
        network=False,
        writable_workspace=False,
        extra=["--volume", f"{SUITE / 'grader'}:/grader_tests:ro"],
    )


def grade_workspace(workspace: Path, artifacts: Path) -> dict:
    artifacts.mkdir(parents=True, exist_ok=True)
    exit_codes = {}
    for index, node_id in enumerate(expected_ids(), start=1):
        exit_codes[node_id] = run_command(
            grader_command(workspace, node_id),
            artifacts / f"grader-{index}.stdout.log",
            artifacts / f"grader-{index}.stderr.log",
            timeout=60,
        )
    checks = build_check_results(expected_ids(), exit_codes)
    result = {
        "checks": checks,
        "all_passed": all(check["status"] == "passed" for check in checks.values()),
    }
    (artifacts / "grader.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
