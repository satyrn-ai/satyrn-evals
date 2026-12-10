"""Prepare, execute, and grade the shared calculator attempt."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from eval_spike.sandbox import IMAGE, docker_command, run_command

ROOT = Path(__file__).resolve().parents[1]
TASK = ROOT / "tasks" / "calculator"
MODEL = os.environ.get("SATYRN_SPIKE_MODEL", "openrouter/qwen/qwen3.8-27b")


@dataclass
class Attempt:
    candidate: str
    run_id: str
    workspace: Path
    artifacts: Path
    agent_exit_code: int | None = None
    grade: dict | None = None


def prepare_attempt(candidate: str) -> Attempt:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{candidate}-{stamp}-{uuid.uuid4().hex[:6]}"
    workspace = ROOT / "workspaces" / run_id
    artifacts = ROOT / "runs" / run_id
    workspace.parent.mkdir(parents=True, exist_ok=True)
    artifacts.mkdir(parents=True)
    shutil.copytree(TASK / "base", workspace)
    return Attempt(candidate, run_id, workspace, artifacts)


def run_pi(attempt: Attempt) -> int:
    prompt = (TASK / "instruction.md").read_text().strip()
    command = docker_command(
        attempt.workspace,
        [
            "pi",
            "--print",
            "--mode",
            "json",
            "--no-session",
            "--model",
            MODEL,
            "--no-extensions",
            "--no-skills",
            "--no-prompt-templates",
            "--no-themes",
            "--no-context-files",
            "--no-approve",
            "--no-mcp",
            "--tools",
            "read,bash,edit,write",
            "--thinking",
            "off",
            prompt,
        ],
        network=True,
        writable_workspace=True,
        include_openrouter=True,
    )
    attempt.agent_exit_code = run_command(
        command,
        stdout_path=attempt.artifacts / "agent.trace.jsonl",
        stderr_path=attempt.artifacts / "agent.stderr.log",
        timeout=600,
    )
    return attempt.agent_exit_code


def grade_attempt(attempt: Attempt) -> dict:
    unchanged = (attempt.workspace / "calculator.test.js").read_bytes() == (
        TASK / "base" / "calculator.test.js"
    ).read_bytes()
    test_exit_code = run_command(
        docker_command(
            attempt.workspace,
            ["node", "--test", "calculator.test.js"],
            network=False,
            writable_workspace=False,
        ),
        stdout_path=attempt.artifacts / "grader.stdout.log",
        stderr_path=attempt.artifacts / "grader.stderr.log",
        timeout=120,
    )
    oracle_passed = unchanged and test_exit_code == 0
    passed = oracle_passed and attempt.agent_exit_code == 0
    attempt.grade = {
        "run_id": attempt.run_id,
        "candidate": attempt.candidate,
        "model": MODEL,
        "image": IMAGE,
        "passed": passed,
        "oracle_passed": oracle_passed,
        "tests_unchanged": unchanged,
        "agent_exit_code": attempt.agent_exit_code,
        "test_exit_code": test_exit_code,
        "workspace": str(attempt.workspace),
        "trace": str(attempt.artifacts / "agent.trace.jsonl"),
    }
    (attempt.artifacts / "result.json").write_text(
        json.dumps(attempt.grade, indent=2) + "\n"
    )
    return attempt.grade
