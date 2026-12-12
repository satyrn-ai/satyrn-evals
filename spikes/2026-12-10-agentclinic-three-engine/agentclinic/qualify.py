"""Qualify the hidden grader through the selected sandbox provider."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from agentclinic.attempt import Attempt
from agentclinic.config import EngineConfig, parse_engine_args
from agentclinic.grading import build_check_results, layout_report, snapshot_hashes
from agentclinic.sandbox import AttemptSandbox
from agentclinic.task import ROOT, expected_ids, prepare_workspace

LANGUAGE_CHECK = "grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language"


async def qualify_graders(config: EngineConfig) -> dict:
    summary = {
        "provider": config.sandbox_provider,
        "expected_ids": expected_ids(),
        "fixtures": {},
    }
    with tempfile.TemporaryDirectory(prefix="satyrn-grader-qualification-") as temporary:
        root = Path(temporary)
        for fixture in ("known-good", "known-broken"):
            workspace = root / fixture / "workspace"
            artifacts = root / fixture / "artifacts"
            prepare_workspace(workspace, fixture)
            artifacts.mkdir(parents=True)
            pristine = snapshot_hashes(workspace)
            attempt = Attempt(
                engine="grader-qualification",
                config=config,
                run_id=f"qualification-{fixture}",
                workspace=workspace,
                artifacts=artifacts,
                pristine=pristine,
            )
            sandbox = AttemptSandbox(attempt)
            exit_codes = {}
            try:
                await sandbox.start_verifier()
                for node_id in expected_ids():
                    result = await sandbox.run_grader(node_id, 60)
                    exit_codes[node_id] = result.exit_code
            finally:
                await sandbox.close()
            checks = build_check_results(expected_ids(), exit_codes)
            report = {
                "checks": checks,
                "all_passed": all(
                    check["status"] == "passed" for check in checks.values()
                ),
                "layout": layout_report(workspace, pristine),
                "sandbox": attempt.sandbox_metadata,
            }
            summary["fixtures"][fixture] = report

    good = summary["fixtures"]["known-good"]
    broken = summary["fixtures"]["known-broken"]
    broken_failed = [
        node_id for node_id, check in broken["checks"].items()
        if check["status"] == "failed"
    ]
    summary["qualified"] = good["all_passed"] and broken_failed == [LANGUAGE_CHECK]
    return summary


def write_evidence(output: Path, summary: dict) -> dict:
    document = {"schema_version": 2, "expected_ids": summary["expected_ids"], "providers": {}}
    if output.exists():
        existing = json.loads(output.read_text())
        if existing.get("schema_version") == 2 and isinstance(existing.get("providers"), dict):
            document = existing
    document["providers"][summary["provider"]] = {
        "qualified": summary["qualified"],
        "fixtures": summary["fixtures"],
    }
    document["qualified"] = set(document["providers"]) == {"fence", "nono"} and all(
        result["qualified"] for result in document["providers"].values()
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, indent=2) + "\n")
    return document


def main() -> None:
    config = parse_engine_args()
    summary = asyncio.run(qualify_graders(config))
    document = write_evidence(ROOT / "evidence/grader-qualification.json", summary)
    print(json.dumps(document, indent=2))
    if not summary["qualified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
