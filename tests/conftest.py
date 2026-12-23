"""Shared fixtures for the test suite."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tests.cases.conftest import loaded_case, temporary_case

__all__ = ["host_profile", "loaded_case", "temporary_case"]

FIXTURE_MODEL_BYTES = b"satyrn evals fixture model\n"


@pytest.fixture
def host_profile(tmp_path: Path) -> Path:
    """Write a host profile with absolute paths and a matching model hash."""
    model_path = tmp_path / "model.gguf"
    model_path.write_bytes(FIXTURE_MODEL_BYTES)
    profile = {
        "schema_version": 2,
        "providers": {"nono": {"package_revision": "0.16.0"}},
        "inference_executable": str(tmp_path / "llama-server"),
        "inference_package_revision": "b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
        "model_path": str(model_path),
        "model_sha256": hashlib.sha256(FIXTURE_MODEL_BYTES).hexdigest(),
        "toolchain_paths": {
            "pi": [str(tmp_path / "pi")],
            "python": [str(tmp_path / "python")],
            "llama.cpp": [str(tmp_path / "llama.cpp")],
            "shell": [str(tmp_path / "sh")],
        },
    }
    profile_path = tmp_path / "host-profile.json"
    profile_path.write_text(json.dumps(profile))
    return profile_path
