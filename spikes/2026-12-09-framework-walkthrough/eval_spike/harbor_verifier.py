"""Verify the calculator snapshot through a sandbox environment."""

from __future__ import annotations

import json

from harbor.models.verifier.result import VerifierResult
from harbor.verifier.base import BaseVerifier

TEST_FILE = "calculator.test.js"


class CalculatorVerifier(BaseVerifier):
    async def verify(self) -> VerifierResult:
        self.environment.set_phase("verifier")
        await self.environment.prepare_verifier_snapshot()
        pristine = (self.task.task_dir / "tests" / TEST_FILE).read_bytes()
        candidate = (self.environment.workspace / TEST_FILE).read_bytes()
        tests_unchanged = candidate == pristine
        result = await self.environment.exec(
            f"node --test {TEST_FILE}",
            cwd="/app",
            timeout_sec=120,
        )
        oracle_passed = tests_unchanged and result.return_code == 0
        reward = 1.0 if oracle_passed else 0.0
        grade = {
            "tests_unchanged": tests_unchanged,
            "test_exit_code": result.return_code,
            "oracle_passed": oracle_passed,
        }
        staging = self.trial_paths.trial_dir / "adapter"
        staging.mkdir(parents=True, exist_ok=True)
        artifacts = {
            "grade.json": json.dumps(grade, indent=2) + "\n",
            "reward.txt": f"{int(reward)}\n",
            "calculator.stdout.log": result.stdout or "",
            "calculator.stderr.log": result.stderr or "",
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
