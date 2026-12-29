"""Prove that the committed record schema accepts version five and no other."""

from __future__ import annotations

import copy
import unittest
from pathlib import Path

from jsonschema import ValidationError

from satyrn_evals.runtime.json import JsonValue, read_json
from tests.schema_helpers import (
    sandbox_metadata,
    validate_record,
    validate_v4_record,
)

FULL_RECORD_PATH: Path = (
    Path(__file__).parents[1] / "docs/research/2026-12-15-nono-trial-record.json"
)


def _object(value: JsonValue) -> dict[str, JsonValue]:
    """Narrow one JSON object, so a case can change its members."""
    assert isinstance(value, dict)
    return value


CASE_CHECK: str = "tests/test_home.py::test_home_renders"


def public_record(
    *, schema_version: int = 5, provider: str = "nono"
) -> dict[str, JsonValue]:
    """Return one complete version five record."""
    return {
        "schema_version": schema_version,
        "case": "agentclinic-01-home-page",
        "case_sha256": "a" * 64,
        "engine": "pydantic-evals",
        "run_id": "pydantic-evals-20261212T000000Z-abc123",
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
        "model_sha256": "f" * 64,
        "agent_exit_code": None,
        "checks": {CASE_CHECK: {"status": "passed", "exit_code": 0}},
        "layout": {"created": [], "modified": [], "out_of_layout": []},
        "sandbox": sandbox_metadata(provider),
        "artifacts": {
            "root": "runs/pydantic-evals-20261212T000000Z-abc123",
            "trace": "agent.trace.jsonl",
            "stderr": "agent.stderr.log",
            "grader": "grader.json",
            "model_profile": "model-profile.json",
        },
        "timing": {
            "started_at": "2026-12-12T00:00:00+00:00",
            "finished_at": "2026-12-12T00:00:01+00:00",
            "duration_seconds": 1,
        },
        "metrics": {
            "trace": "measured",
            "turns": 2,
            "tool_calls": 2,
            "failed_tool_calls": 0,
            "tokens": {"input": 200, "output": 40, "total": 240},
            "tokens_per_second": {
                "requests": 1,
                "output_median": 40.08,
                "prompt_median": 1025.59,
            },
            "budget": {
                "peak_prompt_tokens": 354,
                "window": 32768,
                "fraction": 0.0108,
            },
            "compactions": {"count": 0, "exercised": False},
        },
    }


class PublicSchemaTests(unittest.TestCase):
    def test_public_schema_accepts_a_version_five_record(self) -> None:
        validate_record(public_record())

    def test_a_version_five_record_without_the_trace_field_is_accepted(
        self,
    ) -> None:
        """A v5 record that predates the trace state must still validate.

        The historical records arrive from the other branch, and the field
        is an addition. Its absence names no corruption and no measurement.
        """
        record = public_record()
        del _object(record["metrics"])["trace"]

        validate_record(record)

    def test_the_corrupt_trace_state_is_accepted(self) -> None:
        record = public_record()
        _object(record["metrics"])["trace"] = "corrupt"

        validate_record(record)

    def test_an_unknown_trace_state_is_rejected(self) -> None:
        record = public_record()
        _object(record["metrics"])["trace"] = "unreadable"

        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_the_proxy_stage_is_accepted(self) -> None:
        """The public fault vocabulary names the proxy that the agent used."""
        record = public_record()
        record["error"] = {"stage": "proxy", "message": "proxy: startup failed"}

        validate_record(record)

    def test_a_historical_hardware_stage_still_validates(self) -> None:
        """The earlier records reported a proxy fault as a hardware fault."""
        record = public_record()
        record["error"] = {"stage": "hardware", "message": "proxy: startup failed"}

        validate_record(record)

    def test_an_unknown_error_stage_is_rejected(self) -> None:
        record = public_record()
        record["error"] = {"stage": "gpu", "message": "unexpected"}

        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_the_model_outcome_reasons_are_accepted(self) -> None:
        for reason in ("timeout", "parser_error", "request_limit"):
            with self.subTest(reason=reason):
                record = public_record()
                record["outcome_reason"] = reason

                validate_record(record)

    def test_an_unknown_outcome_reason_is_rejected(self) -> None:
        record = public_record()
        record["outcome_reason"] = "gpu_fault"

        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_a_version_four_record_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            validate_record(public_record(schema_version=4))

    def test_a_version_three_record_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            validate_record(public_record(schema_version=3))

    def test_a_record_without_a_model_weights_digest_is_rejected(self) -> None:
        record = public_record()
        del record["model_sha256"]

        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_a_record_with_an_empty_model_profile_digest_is_rejected(self) -> None:
        record = public_record()
        _object(record["sandbox"])["model_profile_sha256"] = ""

        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_the_nono_provider_is_accepted(self) -> None:
        validate_record(public_record(provider="nono"))

    def test_an_unknown_provider_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            validate_record(public_record(provider="docker"))

    def test_an_unknown_sandbox_field_is_rejected(self) -> None:
        record = public_record()
        _object(record["sandbox"])["provider_epoch"] = "0.16"
        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_a_qualified_hardware_block_without_evidence_is_rejected(self) -> None:
        record = public_record()
        hardware = _object(_object(record["sandbox"])["hardware"])
        hardware["qualified"] = True
        hardware["offload_evidence"] = ""
        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_unqualified_hardware_without_evidence_is_accepted(self) -> None:
        record = public_record()
        hardware = _object(_object(record["sandbox"])["hardware"])
        hardware["qualified"] = False
        hardware["offload_evidence"] = ""
        validate_record(record)

    def test_a_malformed_check_key_and_value_is_rejected(self) -> None:
        record = public_record()
        record["checks"] = {"not a node id": {"status": "unknown", "exit_code": "no"}}
        with self.assertRaises(ValidationError):
            validate_record(record)

    def test_a_check_with_a_malformed_value_is_rejected(self) -> None:
        record = public_record()
        outcome = _object(_object(record["checks"])[CASE_CHECK])
        outcome["exit_code"] = "not an integer"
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
            "model_profile_sha256",
            "platform",
            "architecture",
            "hardware",
            "preflight",
            "cleanup",
        )
        for field in required:
            with self.subTest(field=field):
                record = copy.deepcopy(public_record())
                del _object(record["sandbox"])[field]
                with self.assertRaises(ValidationError):
                    validate_record(record)


class ArchivedSchemaTests(unittest.TestCase):
    def test_the_historical_full_record_validates_against_version_four(self) -> None:
        record = _object(read_json(FULL_RECORD_PATH))

        validate_v4_record(record)

    def test_the_historical_full_record_does_not_validate_against_version_five(
        self,
    ) -> None:
        record = _object(read_json(FULL_RECORD_PATH))

        with self.assertRaises(ValidationError):
            validate_record(record)
