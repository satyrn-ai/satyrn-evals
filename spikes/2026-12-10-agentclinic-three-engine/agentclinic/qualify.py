"""Qualify the hidden grader against the supplied good and broken fixtures."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from agentclinic.grading import grade_workspace, layout_report, snapshot_hashes
from agentclinic.task import ROOT, expected_ids, prepare_workspace

LANGUAGE_CHECK = "grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language"


def main() -> None:
    run = ROOT / "runs" / f"qualification-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    summary = {"expected_ids": expected_ids(), "fixtures": {}}
    for fixture in ("known-good", "known-broken"):
        workspace = run / fixture / "workspace"
        artifacts = run / fixture / "artifacts"
        prepare_workspace(workspace, fixture)
        pristine = snapshot_hashes(workspace)
        grade = grade_workspace(workspace, artifacts)
        report = {
            **grade,
            "layout": layout_report(workspace, pristine),
            "workspace": str(workspace),
            "artifacts": str(artifacts),
        }
        summary["fixtures"][fixture] = report
        (artifacts / "qualification.json").write_text(json.dumps(report, indent=2) + "\n")

    good = summary["fixtures"]["known-good"]
    broken = summary["fixtures"]["known-broken"]
    good_passed = good["all_passed"]
    broken_failed = [
        node_id for node_id, check in broken["checks"].items() if check["status"] == "failed"
    ]
    summary["qualified"] = good_passed and broken_failed == [LANGUAGE_CHECK]
    (run / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if not summary["qualified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
