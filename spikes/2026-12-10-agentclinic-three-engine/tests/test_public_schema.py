from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from jsonschema import ValidationError

from tests.schema_helpers import sandbox_metadata, validate_record


def public_record() -> dict:
    return {
        "schema_version": 3,
        "task": "satyrn/mellum-agentclinic-easy-phase1",
        "engine": "custom",
        "run_id": "custom-test",
        "status": "sandbox_failed",
        "mechanical_status": "invalid",
        "check_status": "incomplete",
        "agent": {
            "name": "pi",
            "version": "1.6.1",
            "model": "satyrn-local/qwen3.8-27b",
            "reasoning": "off",
        },
        "model": "satyrn-local/qwen3.8-27b",
        "agent_exit_code": None,
        "checks": {},
        "layout": {"created": [], "modified": [], "out_of_layout": []},
        "artifacts": {
            "root": "runs/custom-test",
            "trace": "agent.trace.jsonl",
            "stderr": "agent.stderr.log",
            "grader": "grader.json",
        },
        "timing": {
            "started_at": "2026-12-12T00:00:00+00:00",
            "finished_at": "2026-12-12T00:00:01+00:00",
            "duration_seconds": 1,
        },
        "sandbox": sandbox_metadata(),
    }


class PublicSchemaTests(unittest.TestCase):
    def test_schema_three_accepts_both_providers(self) -> None:
        for provider in ("fence", "nono"):
            with self.subTest(provider=provider):
                record = public_record()
                record["sandbox"]["provider"] = provider
                validate_record(record)

    def test_retained_version_one_and_two_records_are_rejected(self) -> None:
        evidence = Path(__file__).parents[1] / "evidence"
        for name in ("custom-result.json", "pydantic-result.json", "harbor-result.json"):
            with self.subTest(record=name):
                with self.assertRaises(ValidationError):
                    validate_record(json.loads((evidence / name).read_text()))
        version_two = public_record()
        version_two["schema_version"] = 2
        with self.assertRaises(ValidationError):
            validate_record(version_two)

    def test_unknown_provider_is_rejected(self) -> None:
        record = public_record()
        record["sandbox"]["provider"] = "docker"
        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_retained_fence_revision_field_is_rejected(self) -> None:
        record = public_record()
        record["sandbox"]["fence_package_revision"] = "0.1.68+commit"
        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_all_provider_neutral_sandbox_fields_are_required(self) -> None:
        required = (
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
        )
        for field in required:
            with self.subTest(field=field):
                record = copy.deepcopy(public_record())
                del record["sandbox"][field]
                with self.assertRaises(ValidationError):
                    validate_record(record)


if __name__ == "__main__":
    unittest.main()
