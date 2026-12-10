"""Prepare, execute, grade, and record one shared AgentClinic attempt."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from agentclinic.grading import grade_workspace, layout_report, snapshot_hashes
from agentclinic.sandbox import agent_command, run_command, run_command_async
from agentclinic.task import ROOT, load_instruction, prepare_workspace

MODEL = os.environ.get("SATYRN_SPIKE_MODEL", "openrouter/qwen/qwen3.8-27b")
TASK_ID = "satyrn/mellum-agentclinic-easy-phase1"


@dataclass
class Attempt:
    engine: str
    run_id: str
    workspace: Path
    artifacts: Path
    pristine: dict[str, str]
    started_at: datetime | None = None
    finished_at: datetime | None = None
    agent_exit_code: int | None = None
    grade: dict | None = None


def prepare_attempt(engine: str) -> Attempt:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{engine}-{stamp}-{uuid.uuid4().hex[:6]}"
    workspace = ROOT / "workspaces" / run_id
    artifacts = ROOT / "runs" / run_id
    artifacts.mkdir(parents=True)
    prepare_workspace(workspace)
    pristine = snapshot_hashes(workspace)
    instruction = load_instruction()
    (artifacts / "instruction.md").write_text(instruction + "\n")
    (artifacts / "pristine.json").write_text(json.dumps(pristine, indent=2) + "\n")
    (artifacts / "agent-config.json").write_text(
        json.dumps(
            {
                "name": "pi", "version": "1.6.1", "model": MODEL,
                "reasoning": "off", "session": "disabled", "timeout_seconds": 600,
            },
            indent=2,
        )
        + "\n"
    )
    return Attempt(engine, run_id, workspace, artifacts, pristine)


def run_pi(attempt: Attempt) -> int:
    attempt.started_at = datetime.now(UTC)
    instruction = (attempt.artifacts / "instruction.md").read_text().strip()
    attempt.agent_exit_code = run_command(
        agent_command(attempt.workspace, instruction, MODEL),
        attempt.artifacts / "agent.trace.jsonl",
        attempt.artifacts / "agent.stderr.log",
        timeout=600,
    )
    return attempt.agent_exit_code


async def run_pi_async(attempt: Attempt) -> int:
    attempt.started_at = datetime.now(UTC)
    instruction = (attempt.artifacts / "instruction.md").read_text().strip()
    attempt.agent_exit_code = await run_command_async(
        agent_command(attempt.workspace, instruction, MODEL),
        attempt.artifacts / "agent.trace.jsonl",
        attempt.artifacts / "agent.stderr.log",
        timeout=600,
    )
    return attempt.agent_exit_code


def status_for(agent_exit_code: int | None, grade: dict) -> str:
    exit_codes = [check["exit_code"] for check in grade["checks"].values()]
    if agent_exit_code == 124 or 124 in exit_codes:
        return "stopped"
    if agent_exit_code != 0:
        return "agent_failed"
    if any(code is not None and code not in {0, 1} for code in exit_codes):
        return "grader_failed"
    return "passed" if grade["all_passed"] else "failed"


def write_public_record(attempt: Attempt) -> dict:
    if attempt.grade is None:
        raise ValueError("Grade the attempt before writing its public record")
    attempt.finished_at = datetime.now(UTC)
    started = attempt.started_at or attempt.finished_at
    record = {
        "schema_version": 1,
        "task": TASK_ID,
        "engine": attempt.engine,
        "run_id": attempt.run_id,
        "status": status_for(attempt.agent_exit_code, attempt.grade),
        "agent": {
            "name": "pi", "version": "1.6.1", "model": MODEL, "reasoning": "off",
        },
        "model": MODEL,
        "agent_exit_code": attempt.agent_exit_code,
        "checks": attempt.grade["checks"],
        "layout": layout_report(attempt.workspace, attempt.pristine),
        "artifacts": {
            "root": f"runs/{attempt.run_id}",
            "trace": "agent.trace.jsonl",
            "stderr": "agent.stderr.log",
            "grader": "grader.json",
        },
        "timing": {
            "started_at": started.isoformat(),
            "finished_at": attempt.finished_at.isoformat(),
            "duration_seconds": (attempt.finished_at - started).total_seconds(),
        },
    }
    (attempt.artifacts / "result.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def grade_attempt(attempt: Attempt) -> dict:
    attempt.grade = grade_workspace(attempt.workspace, attempt.artifacts)
    return attempt.grade
