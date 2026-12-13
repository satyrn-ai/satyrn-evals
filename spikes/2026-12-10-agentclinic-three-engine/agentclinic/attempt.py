"""Prepare, execute, grade, and record one shared AgentClinic attempt."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentclinic.config import EngineConfig
from agentclinic.grading import layout_report, snapshot_hashes
from agentclinic.sandbox import AttemptStageError, AttemptSandbox
from agentclinic.task import ROOT, expected_ids, load_instruction, prepare_workspace
from satyrn_sandbox.agent import PI_AGENT, AgentSpec
from agentclinic.verifier_common import build_check_results

MODEL = "satyrn-local/qwen3.8-27b"
TASK_ID = "satyrn/mellum-agentclinic-easy-phase1"


@dataclass
class Attempt:
    engine: str
    config: EngineConfig
    run_id: str
    workspace: Path
    artifacts: Path
    pristine: dict[str, str]
    started_at: datetime | None = None
    finished_at: datetime | None = None
    agent_exit_code: int | None = None
    grade: dict | None = None
    sandbox: Any | None = None
    sandbox_metadata: dict | None = None
    error: dict | None = None
    grader_started: bool = False
    agent: AgentSpec = PI_AGENT


def prepare_attempt(
    engine: str, config: EngineConfig, agent: AgentSpec = PI_AGENT
) -> Attempt:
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
                **agent.metadata(),
                "session": "disabled",
                "timeout_seconds": agent.timeout_seconds,
                "command_sha256": agent.digest(),
            },
            indent=2,
        )
        + "\n"
    )
    return Attempt(engine, config, run_id, workspace, artifacts, pristine, agent=agent)


async def run_agent_async(attempt: Attempt) -> int:
    attempt.started_at = datetime.now(UTC)
    if attempt.sandbox is None:
        AttemptSandbox(attempt)
    await attempt.sandbox.start()
    instruction = (attempt.artifacts / "instruction.md").read_text().strip()
    result = await attempt.sandbox.run_agent(instruction)
    attempt.agent_exit_code = result.exit_code
    return result.exit_code


def empty_grade() -> dict:
    return {"checks": {}, "all_passed": False}


async def grade_attempt_async(attempt: Attempt) -> dict:
    if attempt.sandbox is None:
        raise AttemptStageError("preflight", "The attempt sandbox was not created")
    attempt.grader_started = True
    from agentclinic.task import expected_ids

    exit_codes = {}
    for index, node_id in enumerate(expected_ids(), start=1):
        result = await attempt.sandbox.run_grader(node_id, index)
        exit_codes[node_id] = result.exit_code
    checks = build_check_results(expected_ids(), exit_codes)
    attempt.grade = {
        "checks": checks,
        "all_passed": all(check["status"] == "passed" for check in checks.values()),
    }
    (attempt.artifacts / "grader.json").write_text(
        json.dumps(attempt.grade, indent=2) + "\n"
    )
    return attempt.grade


MECHANICAL_FAILURES = {"preflight", "proxy", "hardware", "cleanup", "verifier", "engine"}


def mechanical_status_for(
    agent_exit_code: int | None,
    grade: dict,
    layout: dict,
    error: dict | None = None,
    sandbox_metadata: dict | None = None,
) -> str:
    """Report what the sandbox and the harness did, apart from the result.

    A valid trial shows that the engine and the sandbox completed. It says
    nothing about the quality of the code the agent wrote.
    """
    stage = (error or {}).get("stage")
    if stage in MECHANICAL_FAILURES:
        return "invalid"
    if agent_exit_code not in {0, None}:
        return "invalid"
    exit_codes = [check["exit_code"] for check in grade["checks"].values()]
    if any(code in {123, 124, 125} for code in exit_codes if code is not None):
        return "invalid"
    if len(grade["checks"]) != len(expected_ids()):
        return "invalid"
    if not layout:
        return "invalid"
    cleanup = ((sandbox_metadata or {}).get("cleanup") or {})
    if cleanup and not cleanup.get("complete", True):
        return "invalid"
    return "valid"


def check_status_for(grade: dict) -> str:
    """Report the outcome of the graded checks only."""
    if not grade["checks"]:
        return "incomplete"
    return "passed" if grade["all_passed"] else "failed"


def status_for(agent_exit_code: int | None, grade: dict, error: dict | None = None) -> str:
    stage = (error or {}).get("stage")
    if stage in {"preflight", "proxy", "hardware", "cleanup"}:
        return "sandbox_failed"
    exit_codes = [check["exit_code"] for check in grade["checks"].values()]
    if agent_exit_code == 125 or 125 in exit_codes:
        return "sandbox_failed"
    if stage == "stopped" or agent_exit_code == 124 or 124 in exit_codes:
        return "stopped"
    if stage == "verifier":
        return "grader_failed"
    if stage == "agent" or agent_exit_code not in {0, None}:
        return "agent_failed"
    if stage == "engine":
        return "engine_failed"
    if any(code is not None and code not in {0, 1} for code in exit_codes):
        return "grader_failed"
    return "passed" if grade["all_passed"] and grade["checks"] else "failed"


async def close_attempt(attempt: Attempt) -> None:
    if attempt.sandbox is None:
        return
    try:
        await attempt.sandbox.close()
    except AttemptStageError as error:
        attempt.error = {"stage": error.stage, "message": str(error)}
    finally:
        attempt.sandbox_metadata = attempt.sandbox.metadata()


def write_public_record(attempt: Attempt) -> dict:
    if attempt.sandbox_metadata is None:
        raise ValueError("Sandbox metadata is required for a public record")
    if attempt.grade is None:
        attempt.grade = empty_grade()
    attempt.finished_at = datetime.now(UTC)
    started = attempt.started_at or attempt.finished_at
    layout = (
        layout_report(attempt.workspace, attempt.pristine)
        if attempt.workspace.exists()
        else {"created": [], "modified": [], "out_of_layout": []}
    )
    record = {
        "schema_version": 3,
        "task": TASK_ID,
        "engine": attempt.engine,
        "run_id": attempt.run_id,
        "status": status_for(attempt.agent_exit_code, attempt.grade, attempt.error),
        "mechanical_status": mechanical_status_for(
            attempt.agent_exit_code,
            attempt.grade,
            layout,
            attempt.error,
            attempt.sandbox_metadata,
        ),
        "check_status": check_status_for(attempt.grade),
        "agent": attempt.agent.metadata(),
        "model": MODEL,
        "agent_exit_code": attempt.agent_exit_code,
        "checks": attempt.grade["checks"],
        "layout": layout,
        "sandbox": attempt.sandbox_metadata,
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
    if attempt.error is not None:
        record["error"] = attempt.error
    (attempt.artifacts / "result.json").write_text(json.dumps(record, indent=2) + "\n")
    return record
