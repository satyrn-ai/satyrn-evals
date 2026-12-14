"""Prove that the committed record schema accepts version four and no other."""

from __future__ import annotations

import copy
import unittest

from jsonschema import ValidationError

from satyrn_evals.runtime.json import JsonValue
from tests.runtime.schema_helpers import sandbox_metadata, validate_record


def _object(value: JsonValue) -> dict[str, JsonValue]:
    """Narrow one JSON object, so a case can change its members."""
    assert isinstance(value, dict)
    return value


def public_record(
    *, schema_version: int = 4, provider: str = "nono"
) -> dict[str, JsonValue]:
    """Return one complete version four record."""
    return {
        "schema_version": schema_version,
        "case": "m3-home-page",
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
        "agent_exit_code": None,
        "checks": {},
        "layout": {"created": [], "modified": [], "out_of_layout": []},
        "sandbox": sandbox_metadata(provider),
        "artifacts": {
            "root": "runs/pydantic-evals-20261212T000000Z-abc123",
            "trace": "agent.trace.jsonl",
            "stderr": "agent.stderr.log",
            "grader": "grader.json",
        },
        "timing": {
            "started_at": "2026-12-12T00:00:00+00:00",
            "finished_at": "2026-12-12T00:00:01+00:00",
            "duration_seconds": 1,
        },
        "metrics": {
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
                "window": 32000,
                "fraction": 0.0111,
            },
            "compactions": {"count": 0, "exercised": False},
        },
    }


class PublicSchemaTests(unittest.TestCase):
    def test_public_schema_accepts_a_version_four_record(self) -> None:
        validate_record(public_record())

    def test_a_version_three_record_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            validate_record(public_record(schema_version=3))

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
                del _object(record["sandbox"])[field]
                with self.assertRaises(ValidationError):
                    validate_record(record)
