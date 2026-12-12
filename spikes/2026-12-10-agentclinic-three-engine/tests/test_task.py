from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agentclinic.grading import build_check_results, layout_report, snapshot_hashes
from agentclinic.task import ROOT, expected_ids, load_instruction, prepare_workspace


class TaskContractTests(unittest.TestCase):
    def test_instruction_joins_project_context_in_order(self) -> None:
        paths = [
            ROOT / "suite/base/specs/mission.md",
            ROOT / "suite/base/specs/roadmap.md",
            ROOT / "suite/base/specs/tech-stack.md",
            ROOT / "suite/prompts/01.md",
        ]
        self.assertEqual(
            load_instruction(),
            "\n\n".join(path.read_text().strip() for path in paths),
        )

    def test_expected_ids_are_the_four_phase_one_checks(self) -> None:
        self.assertEqual(
            expected_ids(),
            json.loads((ROOT / "suite/expected.json").read_text()),
        )
        self.assertEqual(len(expected_ids()), 4)

    def test_workspace_contains_no_hidden_grader(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary) / "workspace"
            prepare_workspace(workspace)
            self.assertTrue((workspace / "specs/mission.md").is_file())
            self.assertFalse((workspace / "grader").exists())
            self.assertFalse((workspace / "grader_tests").exists())
            self.assertFalse((workspace / "expected.json").exists())

    def test_known_broken_differs_only_by_missing_language(self) -> None:
        good = ROOT / "suite/fixtures/known-good"
        broken = ROOT / "suite/fixtures/known-broken"
        good_files = {p.relative_to(good) for p in good.rglob("*") if p.is_file()}
        broken_files = {p.relative_to(broken) for p in broken.rglob("*") if p.is_file()}
        self.assertEqual(good_files, broken_files)
        changed = [
            path
            for path in sorted(good_files)
            if (good / path).read_bytes() != (broken / path).read_bytes()
        ]
        self.assertEqual(changed, [Path("templates/base.html")])
        self.assertIn('<html lang="en">', (good / changed[0]).read_text())
        self.assertIn("<html>", (broken / changed[0]).read_text())

    def test_qualification_fixture_is_an_overlay_on_the_base_project(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary) / "workspace"
            prepare_workspace(workspace, "known-good")
            self.assertTrue((workspace / "pyproject.toml").is_file())
            self.assertTrue((workspace / "uv.lock").is_file())
            self.assertTrue((workspace / "app.py").is_file())

    def test_missing_expected_id_is_a_failed_check(self) -> None:
        results = build_check_results(["first", "missing"], {"first": 0})
        self.assertEqual(results["first"], {"status": "passed", "exit_code": 0})
        self.assertEqual(results["missing"], {"status": "failed", "exit_code": None})

    def test_layout_report_separates_path_violations_from_test_results(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary) / "workspace"
            prepare_workspace(workspace)
            pristine = snapshot_hashes(workspace)
            (workspace / "templates").mkdir(exist_ok=True)
            (workspace / "templates/home.html").write_text("allowed")
            (workspace / "notes.txt").write_text("outside")
            (workspace / "__pycache__").mkdir()
            (workspace / "__pycache__/ignored.pyc").write_bytes(b"ignored")
            report = layout_report(workspace, pristine)
            self.assertEqual(report["out_of_layout"], ["notes.txt"])
            self.assertNotIn("__pycache__/ignored.pyc", report["created"])
            self.assertEqual(build_check_results(["check"], {"check": 0})["check"]["status"], "passed")


if __name__ == "__main__":
    unittest.main()
