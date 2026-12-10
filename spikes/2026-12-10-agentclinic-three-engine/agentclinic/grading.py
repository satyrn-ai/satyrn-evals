"""Run hidden AgentClinic checks and report workspace layout changes."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import subprocess
from pathlib import Path

from agentclinic.task import SUITE, expected_ids

IMAGE = os.environ.get("SATYRN_AGENTCLINIC_IMAGE", "satyrn-agentclinic-spike:latest")


def snapshot_hashes(workspace: Path) -> dict[str, str]:
    return {
        path.relative_to(workspace).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    }


def _matches(relative: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(relative, pattern) for pattern in patterns)


def layout_report(workspace: Path, pristine: dict[str, str]) -> dict:
    layout = json.loads((SUITE / "layout.json").read_text())
    current = snapshot_hashes(workspace)
    ignore = layout.get("ignore", [])
    allow = layout.get("allow", [])
    created = sorted(
        path for path in current.keys() - pristine.keys() if not _matches(path, ignore)
    )
    modified = sorted(
        path
        for path in current.keys() & pristine.keys()
        if current[path] != pristine[path] and not _matches(path, ignore)
    )
    outside = sorted(path for path in created + modified if not _matches(path, allow))
    return {"created": created, "modified": modified, "out_of_layout": outside}


def build_check_results(expected: list[str], exit_codes: dict[str, int]) -> dict[str, dict]:
    return {
        node_id: {
            "status": "passed" if exit_codes.get(node_id) == 0 else "failed",
            "exit_code": exit_codes.get(node_id),
        }
        for node_id in expected
    }


def grader_command(workspace: Path, node_id: str) -> list[str]:
    mounted_id = node_id.replace("grader_tests/", "/grader_tests/", 1)
    return [
        "docker", "run", "--rm", "--init", "--network", "none",
        "--cpus", "2", "--memory", "4g", "--pids-limit", "256",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
        "--tmpfs", "/tmp:rw,nosuid,nodev",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--volume", f"{workspace}:/app:ro",
        "--volume", f"{SUITE / 'grader'}:/grader_tests:ro",
        "--workdir", "/app",
        "--env", "HOME=/tmp",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "UV_PROJECT_ENVIRONMENT=/opt/venv",
        IMAGE,
        "uv", "run", "--frozen", "--no-sync", "python", "-m", "pytest",
        "-q", "-p", "no:cacheprovider", mounted_id,
    ]


def run_command(command: list[str], stdout_path: Path, stderr_path: Path, timeout: int) -> int:
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        try:
            return subprocess.run(
                command, stdout=stdout, stderr=stderr, timeout=timeout, check=False
            ).returncode
        except FileNotFoundError:
            return 127
        except subprocess.TimeoutExpired:
            return 124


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
