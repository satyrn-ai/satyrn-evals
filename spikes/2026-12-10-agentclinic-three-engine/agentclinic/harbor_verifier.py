"""Verify the shared AgentClinic snapshot through a sandbox environment."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

from harbor.models.verifier.result import VerifierResult
from harbor.verifier.base import BaseVerifier

from agentclinic.verifier_common import build_check_results
from agentclinic.verifier_common import layout_report as shared_layout_report


class AgentClinicVerifier(BaseVerifier):
    async def verify(self) -> VerifierResult:
        self.environment.set_phase("verifier")
        await self.environment.prepare_verifier_snapshot()
        tests_dir = self.task.task_dir / "tests"
        expected = json.loads((tests_dir / "expected.json").read_text())
        exit_codes = {}
        for node_id in expected:
            mounted_id = node_id.replace(
                "grader_tests/", "/tests/grader_tests/", 1
            )
            command = (
                "python3 -m pytest -q -p no:cacheprovider --rootdir /tests "
                "--confcutdir /tests " + shlex.quote(mounted_id)
            )
            result = await self.environment.exec(
                command,
                cwd="/app",
                timeout_sec=60,
            )
            if not Path("/tmp/verifier-nono.txt").exists():
                Path("/tmp/verifier-nono.txt").write_text(
                    f"code={result.return_code}\nOUT={result.stdout}\nERR={result.stderr}"
                )
            if not Path("/tmp/verifier-check.txt").exists():
                Path("/tmp/verifier-check.txt").write_text(
                    f"code={result.return_code}\n{result.stdout}\n{result.stderr}"
                )
            exit_codes[node_id] = result.return_code
        checks = build_check_results(expected, exit_codes)
        grade = {
            "checks": checks,
            "all_passed": all(
                check["status"] == "passed" for check in checks.values()
            ),
        }
        layout = json.loads((tests_dir / "layout.json").read_text())
        pristine = json.loads((tests_dir / "pristine.json").read_text())
        layout_result = shared_layout_report(
            self.environment.workspace, pristine, layout
        )
        reward = 1.0 if grade["all_passed"] else 0.0
        staging = self.trial_paths.trial_dir / "adapter"
        staging.mkdir(parents=True, exist_ok=True)
        artifacts = {
            "checks.json": json.dumps(grade, indent=2) + "\n",
            "layout.json": json.dumps(layout_result, indent=2) + "\n",
            "reward.txt": f"{int(reward)}\n",
        }
        for name, content in artifacts.items():
            staged = staging / name
            staged.write_text(content)
            container_path = f"/logs/verifier/{name}"
            await self.environment.upload_file(staged, container_path)
            await self.environment.download_file(
                container_path, self.trial_paths.verifier_dir / name
            )
        return VerifierResult(rewards={"reward": reward})
