"""Validate a public record against the committed record schema."""

from __future__ import annotations

from pathlib import Path

from jsonschema import Draft202012Validator

from satyrn_evals.runtime.json import JsonValue, read_json

SCHEMA_PATH: Path = (
    Path(__file__).parents[1] / "src/satyrn_evals/runtime/record.schema.json"
)
V4_SCHEMA_PATH: Path = (
    Path(__file__).parents[1] / "src/satyrn_evals/runtime/record.v4.schema.json"
)


def _object(value: JsonValue) -> dict[str, JsonValue]:
    """Narrow one JSON object."""
    assert isinstance(value, dict)
    return value


SCHEMA: dict[str, JsonValue] = _object(read_json(SCHEMA_PATH))
Draft202012Validator.check_schema(SCHEMA)
V4_SCHEMA: dict[str, JsonValue] = _object(read_json(V4_SCHEMA_PATH))
Draft202012Validator.check_schema(V4_SCHEMA)


def validate_record(record: dict[str, JsonValue]) -> None:
    """Refuse a record that the committed schema does not accept."""
    # The jsonschema stub types validate() with an untyped record.
    Draft202012Validator(SCHEMA).validate(record)  # pyright: ignore[reportUnknownMemberType]


def validate_v4_record(record: dict[str, JsonValue]) -> None:
    """Refuse a historical record that the archived version 4 schema rejects."""
    # The jsonschema stub types validate() with an untyped record.
    Draft202012Validator(V4_SCHEMA).validate(record)  # pyright: ignore[reportUnknownMemberType]


def sandbox_metadata(provider: str = "nono") -> dict[str, JsonValue]:
    """Return one sandbox block, with the provider under test."""
    return {
        "provider": provider,
        "package_revision": "0.16.0+satyrn.1",
        "inference_package_revision": "b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
        "agent_profile_sha256": "a" * 64,
        "verifier_profile_sha256": "b" * 64,
        "inference_profile_sha256": "d" * 64,
        "host_profile_sha256": "c" * 64,
        "model_profile_sha256": "e" * 64,
        "platform": "Linux",
        "architecture": "x86_64",
        "hardware": {
            "requested": True,
            "qualified": True,
            "offload_evidence": "CUDA test evidence",
        },
        "preflight": {"qualified": True, "capabilities": ["loopback-only"]},
        "cleanup": {"complete": True, "error": None},
    }
