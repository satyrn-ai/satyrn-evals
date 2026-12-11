from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from agentclinic.harbor_record import (
    artifact_root_for,
    convert_harbor_record,
    sandbox_from_trial,
)
from tests.schema_helpers import sandbox_metadata, validate_record


class HarborRecordTests(unittest.TestCase):
    def native_trial(self) -> dict:
        return {
            "task_name": "satyrn/mellum-agentclinic-easy-phase1",
            "trial_name": "agentclinic__test123",
            "config": {
                "agent": {"secret": "not-public"},
                "environment": {"type": "fence", "sandbox": sandbox_metadata()},
            },
            "agent_info": {
                "name": "pi",
                "version": "1.6.1",
                "model_info": {"provider": "satyrn-local", "name": "qwen3.8-27b"},
            },
            "verifier_result": {"rewards": {"reward": 1.0}},
            "exception_info": None,
            "started_at": "2026-12-10T19:00:00Z",
            "finished_at": "2026-12-10T19:00:12Z",
        }

    def grade(self) -> dict:
        return {
            "all_passed": True,
            "checks": {"check": {"status": "passed", "exit_code": 0}},
        }

    def test_native_trial_converts_to_shared_plain_json(self) -> None:
        record = convert_harbor_record(
            self.native_trial(),
            self.grade(),
            {"created": [], "modified": [], "out_of_layout": []},
            run_id="harbor-test",
            artifact_root="runs/harbor-jobs/harbor-test",
        )
        self.assertEqual(record["schema_version"], 2)
        self.assertEqual(record["engine"], "harbor")
        self.assertEqual(record["status"], "passed")
        self.assertEqual(record["agent"]["model"], "satyrn-local/qwen3.8-27b")
        self.assertEqual(record["checks"], self.grade()["checks"])
        self.assertEqual(record["timing"]["duration_seconds"], 12.0)
        self.assertEqual(record["artifacts"]["root"], "runs/harbor-jobs/harbor-test")
        self.assertNotIn("config", record)
        validate_record(record)
        self.assertNotIn("secret", json.dumps(record))
        json.dumps(record)

    def test_persistent_environment_metadata_combines_agent_and_verifier(self) -> None:
        trial = self.native_trial()
        del trial["config"]["environment"]["sandbox"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            metadata = root / "fence-metadata"
            metadata.mkdir()
            agent = copy.deepcopy(sandbox_metadata())
            verifier = copy.deepcopy(sandbox_metadata())
            verifier["agent_profile_sha256"] = ""
            verifier["verifier_profile_sha256"] = "d" * 64
            verifier["hardware"] = {
                "requested": False,
                "qualified": False,
                "offload_evidence": "",
            }
            (metadata / "agent.json").write_text(json.dumps(agent))
            (metadata / "verifier.json").write_text(json.dumps(verifier))
            combined = sandbox_from_trial(root, trial)
        self.assertEqual(combined["agent_profile_sha256"], "a" * 64)
        self.assertEqual(combined["verifier_profile_sha256"], "d" * 64)
        self.assertTrue(combined["cleanup"]["complete"])

    def test_relative_native_path_produces_relative_artifact_root(self) -> None:
        self.assertEqual(
            artifact_root_for(Path("runs/harbor-jobs/job/trial")),
            "runs/harbor-jobs/job/trial",
        )

    def test_native_timeout_maps_to_stopped(self) -> None:
        trial = self.native_trial()
        trial["exception_info"] = {"exception_type": "AgentTimeoutError"}
        trial["verifier_result"] = None
        record = convert_harbor_record(trial, self.grade(), {}, run_id="harbor-timeout")
        self.assertEqual(record["status"], "stopped")
        self.assertEqual(record["agent_exit_code"], 124)
        self.assertEqual(set(record["checks"]), {"check"})

    def test_verifier_timeout_is_grader_failure_not_agent_timeout(self) -> None:
        trial = self.native_trial()
        trial["exception_info"] = {"exception_type": "VerifierTimeoutError"}
        trial["verifier_result"] = None
        record = convert_harbor_record(trial, self.grade(), {}, run_id="harbor-verifier")
        self.assertEqual(record["status"], "grader_failed")
        self.assertEqual(record["agent_exit_code"], 0)
        self.assertEqual(set(record["checks"]), {"check"})

    def test_missing_reward_is_grader_failure(self) -> None:
        trial = self.native_trial()
        trial["exception_info"] = {"exception_type": "RewardFileNotFoundError"}
        trial["verifier_result"] = None
        record = convert_harbor_record(trial, self.grade(), {}, run_id="harbor-reward")
        self.assertEqual(record["status"], "grader_failed")
        self.assertEqual(record["agent_exit_code"], 0)

    def test_environment_setup_failure_is_not_agent_failure(self) -> None:
        trial = self.native_trial()
        trial["exception_info"] = {"exception_type": "EnvironmentSetupError"}
        trial["verifier_result"] = None
        record = convert_harbor_record(trial, self.grade(), {}, run_id="harbor-environment")
        self.assertEqual(record["status"], "sandbox_failed")
        self.assertIsNone(record["agent_exit_code"])


if __name__ == "__main__":
    unittest.main()
