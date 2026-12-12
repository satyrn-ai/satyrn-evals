"""Prepare, execute, and grade the shared calculator attempt."""

from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eval_spike.config import CalculatorConfig
from eval_spike.sandbox import MODEL, TEST_FILE, CalculatorSandbox

ROOT = Path(__file__).resolve().parents[1]
TASK = ROOT / "tasks" / "calculator"


@dataclass
class Attempt:
    candidate: str
    config: CalculatorConfig
    run_id: str
    workspace: Path
    artifacts: Path
    agent_exit_code: int | None = None
    grade: dict | None = None
    sandbox: Any | None = None
    sandbox_metadata: dict | None = None


def load_instruction() -> str:
    return (TASK / "instruction.md").read_text().strip()


def prepare_attempt(candidate: str, config: CalculatorConfig) -> Attempt:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{candidate}-{stamp}-{uuid.uuid4().hex[:6]}"
    workspace = ROOT / "workspaces" / run_id
    artifacts = ROOT / "runs" / run_id
    workspace.parent.mkdir(parents=True, exist_ok=True)
    artifacts.mkdir(parents=True)
    shutil.copytree(TASK / "base", workspace)
    (artifacts / "instruction.md").write_text(load_instruction() + "\n")
    return Attempt(candidate, config, run_id, workspace, artifacts)


def _record_path(path: Path) -> str:
    """Record a stable worktree-relative path without host prefixes."""
    try:
        return str(Path("<spike-worktree>") / path.relative_to(ROOT))
    except ValueError:
        return str(Path("<run-root>") / path.name)


def grade_attempt(attempt: Attempt, result) -> dict:
    """Grade one attempt without trusting the agent workspace for the oracle."""
    unchanged = (attempt.workspace / TEST_FILE).read_bytes() == (
        TASK / "base" / TEST_FILE
    ).read_bytes()
    oracle_passed = unchanged and result.exit_code == 0
    passed = oracle_passed and attempt.agent_exit_code == 0
    attempt.grade = {
        "run_id": attempt.run_id,
        "candidate": attempt.candidate,
        "sandbox_provider": attempt.config.sandbox_provider,
        "model": MODEL,
        "passed": passed,
        "oracle_passed": oracle_passed,
        "tests_unchanged": unchanged,
        "agent_exit_code": attempt.agent_exit_code,
        "test_exit_code": result.exit_code,
        "workspace": _record_path(attempt.workspace),
        "trace": _record_path(attempt.artifacts / "agent.trace.jsonl"),
        "sandbox": attempt.sandbox_metadata,
    }
    (attempt.artifacts / "result.json").write_text(
        json.dumps(attempt.grade, indent=2) + "\n"
    )
    return attempt.grade


async def run_attempt(attempt: Attempt, *, start_agent: bool = True) -> dict:
    sandbox = attempt.sandbox or CalculatorSandbox(attempt)
    await sandbox.start()
    try:
        if start_agent:
            result = await sandbox.run_agent(load_instruction())
            attempt.agent_exit_code = result.exit_code
        graded = await sandbox.run_grader()
    finally:
        await sandbox.close()
        attempt.sandbox_metadata = sandbox.metadata()
    return grade_attempt(attempt, graded)
