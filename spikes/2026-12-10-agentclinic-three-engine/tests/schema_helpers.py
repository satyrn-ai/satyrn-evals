import json
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_PATH = (
    Path(__file__).parents[1] / "agentclinic/public-record.schema.json"
)
SCHEMA = json.loads(SCHEMA_PATH.read_text())
Draft202012Validator.check_schema(SCHEMA)


def validate_record(record: dict) -> None:
    Draft202012Validator(SCHEMA).validate(record)



def sandbox_metadata() -> dict:
    return {
        "provider": "fence",
        "package_revision": "0.1.68+3e0a1b871bc4187731f55b92de039751214a0032",
        "inference_package_revision": "b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
        "agent_profile_sha256": "a" * 64,
        "verifier_profile_sha256": "b" * 64,
        "inference_profile_sha256": "d" * 64,
        "host_profile_sha256": "c" * 64,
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
