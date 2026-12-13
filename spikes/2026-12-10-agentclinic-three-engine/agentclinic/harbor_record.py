"""Convert native Harbor trial data into the shared public record."""

from __future__ import annotations

import argparse
import copy
import json
from datetime import datetime
from pathlib import Path

from agentclinic.attempt import MODEL, TASK_ID, status_for
from agentclinic.task import ROOT

_SANDBOX_FIELDS = {
    "provider",
    "package_revision",
    "inference_package_revision",
    "agent_profile_sha256",
    "verifier_profile_sha256",
    "inference_profile_sha256",
    "host_profile_sha256",
    "platform",
    "architecture",
    "hardware",
    "preflight",
    "cleanup",
}


def _public_sandbox(metadata: dict) -> dict:
    return {key: copy.deepcopy(value) for key, value in metadata.items() if key in _SANDBOX_FIELDS}


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def artifact_root_for(trial_dir: Path) -> str:
    return trial_dir.resolve().relative_to(ROOT).as_posix()


def sandbox_from_trial(trial_dir: Path, trial: dict) -> dict:
    environment = trial["config"]["environment"]
    configured = environment.get("sandbox")
    if configured is not None:
        return _public_sandbox(configured)
    provider = environment.get("type")
    providers = (provider,) if provider in {"fence", "nono"} else ("fence", "nono")
    paths = [
        path
        for name in providers
        for path in sorted((trial_dir / f"{name}-metadata").glob("*.json"))
    ]
    records = [json.loads(path.read_text()) for path in paths]
    if not records:
        raise ValueError("Harbor trial has no persistent sandbox metadata")
    agent = next(
        (record for record in records if record.get("agent_profile_sha256")),
        records[0],
    )
    combined = copy.deepcopy(agent)
    verifier = next(
        (
            record
            for record in records
            if record.get("verifier_profile_sha256")
            and not record.get("agent_profile_sha256")
        ),
        None,
    )
    if verifier is not None:
        combined["verifier_profile_sha256"] = verifier["verifier_profile_sha256"]
    cleanup_errors = [
        record["cleanup"]["error"]
        for record in records
        if record["cleanup"].get("error")
    ]
    combined["cleanup"] = {
        "complete": all(record["cleanup"]["complete"] for record in records),
        "error": "; ".join(cleanup_errors) if cleanup_errors else None,
    }
    combined["preflight"]["qualified"] = all(
        record["preflight"]["qualified"] for record in records
    )
    return _public_sandbox(combined)


def convert_harbor_record(
    trial: dict, grade: dict, layout: dict, *, run_id: str, artifact_root: str | None = None
) -> dict:
    exception = trial.get("exception_info") or {}
    exception_type = exception.get("exception_type", "")
    error_message = exception_type
    verifier_errors = {
        "RegradeError",
        "RewardFileEmptyError",
        "RewardFileNotFoundError",
        "VerifierOutputParseError",
        "VerifierTimeoutError",
    }
    error_stage = None
    if exception_type == "AgentTimeoutError":
        error_stage = "stopped"
        agent_exit_code = 124
        status = "stopped"
    elif exception_type in verifier_errors:
        error_stage = "verifier"
        agent_exit_code = 0
        status = "grader_failed"
    elif exception_type.startswith("Proxy"):
        error_stage = "proxy"
        agent_exit_code = 125
        status = "sandbox_failed"
    elif exception_type.startswith("Hardware"):
        error_stage = "hardware"
        agent_exit_code = 125
        status = "sandbox_failed"
    elif exception_type.startswith("Cleanup"):
        error_stage = "cleanup"
        agent_exit_code = 125
        status = "sandbox_failed"
    elif exception_type.startswith("Environment"):
        error_stage = "preflight"
        agent_exit_code = None
        status = "sandbox_failed"
    elif exception_type.startswith("Agent") or exception_type == "NonZeroAgentExitCodeError":
        error_stage = "agent"
        agent_exit_code = 1
        status = "agent_failed"
    elif exception_type:
        error_stage = "engine"
        agent_exit_code = None
        status = "engine_failed"
    else:
        agent_exit_code = 0
        status = status_for(agent_exit_code, grade)
        if trial.get("verifier_result") is None:
            status = "grader_failed"
    reward = (trial.get("verifier_result") or {}).get("rewards", {}).get("reward")
    if status == "passed" and reward != 1.0:
        status = "failed"
    started = _time(trial["started_at"])
    finished = _time(trial["finished_at"])
    model_info = trial["agent_info"].get("model_info") or {}
    model = (
        f"{model_info['provider']}/{model_info['name']}"
        if model_info.get("provider") and model_info.get("name")
        else MODEL
    )
    sandbox = trial["config"]["environment"].get("sandbox")
    if sandbox is None:
        raise ValueError("Harbor trial has no sandbox metadata")
    sandbox = _public_sandbox(sandbox)
    if error_stage is None and not sandbox["preflight"]["qualified"]:
        error_stage = "preflight"
        error_message = "sandbox preflight failed"
        agent_exit_code = None
        status = "sandbox_failed"
    elif error_stage is None and sandbox["hardware"]["requested"] and not sandbox["hardware"]["qualified"]:
        error_stage = "hardware"
        error_message = "hardware qualification failed"
        agent_exit_code = 125
        status = "sandbox_failed"
    elif error_stage is None and not sandbox["cleanup"]["complete"]:
        error_stage = "cleanup"
        error_message = sandbox["cleanup"].get("error") or "sandbox cleanup failed"
        agent_exit_code = 125
        status = "sandbox_failed"
    layout_record = {
        "created": layout.get("created", []),
        "modified": layout.get("modified", []),
        "out_of_layout": layout.get("out_of_layout", []),
    }
    record = {
        "schema_version": 3,
        "task": TASK_ID,
        "engine": "harbor",
        "run_id": run_id,
        "status": status,
        "mechanical_status": (
            "valid"
            if status not in {"sandbox_failed", "stopped", "agent_failed", "grader_failed", "engine_failed"}
            and agent_exit_code in {0, None}
            and len(grade["checks"]) == 4
            and layout_record
            and sandbox["cleanup"]["complete"]
            else "invalid"
        ),
        "check_status": (
            "incomplete"
            if not grade["checks"]
            else ("passed" if grade["all_passed"] else "failed")
        ),
        "agent": {
            "name": trial["agent_info"]["name"],
            "version": trial["agent_info"]["version"],
            "model": model,
            "reasoning": "off",
        },
        "model": model,
        "sandbox": sandbox,
        "agent_exit_code": agent_exit_code,
        "checks": grade["checks"],
        "layout": layout_record,
        "artifacts": {
            "root": artifact_root or f"runs/{run_id}",
            "trace": "agent/trajectory.jsonl",
            "stderr": "trial.log",
            "grader": "verifier/checks.json",
            "native_trial": "result.json",
        },
        "timing": {
            "started_at": trial["started_at"],
            "finished_at": trial["finished_at"],
            "duration_seconds": (finished - started).total_seconds(),
        },
    }
    if error_stage is not None:
        record["error"] = {"stage": error_stage, "message": error_message}
    return record


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("trial_dir", type=Path)
    parser.add_argument("run_id")
    args = parser.parse_args()
    trial = json.loads((args.trial_dir / "result.json").read_text())
    trial["config"]["environment"]["sandbox"] = sandbox_from_trial(
        args.trial_dir, trial
    )
    grade = json.loads((args.trial_dir / "verifier/checks.json").read_text())
    layout = json.loads((args.trial_dir / "verifier/layout.json").read_text())
    record = convert_harbor_record(
        trial,
        grade,
        layout,
        run_id=args.run_id,
        artifact_root=artifact_root_for(args.trial_dir),
    )
    output = args.trial_dir / "public-result.json"
    output.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
