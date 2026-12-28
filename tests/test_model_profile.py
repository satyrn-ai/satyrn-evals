"""Prove the schema version 1 model-profile contract."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.sandbox import model_profile as model_profile_module
from satyrn_evals.sandbox.model_profile import (
    ModelSettings,
    load_model_profile,
    write_generated_model_profile,
)


class ModelProfileTest:
    """Write one profile fixture and exercise its contract."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.weights = tmp_path / "weights.gguf"
        self.weights.write_bytes(b"model weights\n")
        self.other_weights = tmp_path / "other-weights.gguf"
        self.other_weights.write_bytes(b"other model weights\n")
        self.profile_path = tmp_path / "model.json"

    def data(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "model": {
                "id": "custom-model",
                "path": str(self.weights),
                "sha256": hashlib.sha256(self.weights.read_bytes()).hexdigest(),
                "context_window": 8192,
                "max_output_tokens": 1024,
                "seed": 7,
                "temperature": 0.25,
                "top_p": 0.9,
            },
        }

    def write(self, data: dict[str, object]) -> None:
        self.profile_path.write_text(json.dumps(data))

    def model(self, data: dict[str, object]) -> dict[str, object]:
        return cast("dict[str, object]", data["model"])

    def load_error(self, data: dict[str, object], pattern: str) -> str:
        self.write(data)
        with pytest.raises(ValueError, match=pattern) as error:
            load_model_profile(self.profile_path)
        return str(error.value)


def test_load_model_profile_hashes_the_validated_profile_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = ModelProfileTest(tmp_path)
    first = fixture.data()
    second_bytes = (json.dumps(fixture.data(), indent=7) + "\n").encode()
    first_bytes = json.dumps(first).encode()
    fixture.profile_path.write_bytes(first_bytes)
    # Read the patched private hook from the module namespace, so its
    # replacement keeps the validated bytes check and the typed signature.
    original_hash = cast(
        "Callable[[ModelSettings, Path], None]",
        model_profile_module.__dict__["require_weights_digest"],
    )

    def replace_after_weights_check(settings: ModelSettings, path: Path) -> None:
        original_hash(settings, path)
        fixture.profile_path.write_bytes(second_bytes)

    monkeypatch.setattr(
        model_profile_module, "require_weights_digest", replace_after_weights_check
    )

    profile = load_model_profile(fixture.profile_path)

    assert profile.profile_sha256 == hashlib.sha256(first_bytes).hexdigest()
    assert profile.profile_sha256 != hashlib.sha256(second_bytes).hexdigest()


def test_load_model_profile_reads_schema_one_and_hashes_exact_bytes(
    tmp_path: Path,
) -> None:
    fixture = ModelProfileTest(tmp_path)
    data = fixture.data()
    model = fixture.model(data)
    profile_bytes = (json.dumps(data, indent=3) + "\n\n").encode()
    fixture.profile_path.write_bytes(profile_bytes)

    profile = load_model_profile(fixture.profile_path)

    assert profile.settings == ModelSettings(
        id="custom-model",
        sha256=cast("str", model["sha256"]),
        context_window=8192,
        max_output_tokens=1024,
        seed=7,
        temperature=0.25,
        top_p=0.9,
    )
    assert profile.path == fixture.weights
    assert profile.source_path == fixture.profile_path
    assert profile.profile_sha256 == hashlib.sha256(profile_bytes).hexdigest()


@pytest.mark.parametrize(
    ("field", "value", "expected_error"),
    [
        pytest.param("id", "", "must be a non-empty string", id="empty-id"),
        pytest.param(
            "id",
            "model with spaces",
            "no whitespace or control characters",
            id="whitespace-id",
        ),
        pytest.param(
            "id",
            "model\nname",
            "no whitespace or control characters",
            id="control-id",
        ),
        pytest.param(
            "path",
            "relative/model.gguf",
            "must be absolute",
            id="relative-path",
        ),
        pytest.param(
            "sha256", "A" * 64, "64 lowercase hexadecimal digits", id="uppercase-digest"
        ),
        pytest.param(
            "sha256", "0" * 63, "64 lowercase hexadecimal digits", id="short-digest"
        ),
        pytest.param(
            "context_window", 0, "must be a positive integer", id="zero-context-window"
        ),
        pytest.param(
            "max_output_tokens",
            -1,
            "must be a positive integer",
            id="negative-output-limit",
        ),
        pytest.param("seed", -1, "must be a non-negative integer", id="negative-seed"),
        pytest.param(
            "temperature",
            -0.1,
            "must be finite and non-negative",
            id="negative-temperature",
        ),
        pytest.param(
            "temperature",
            float("inf"),
            "must be finite and non-negative",
            id="infinite-temperature",
        ),
        pytest.param(
            "top_p", 0, "must be greater than 0 and at most 1", id="zero-top-p"
        ),
        pytest.param(
            "top_p", 1.1, "must be greater than 0 and at most 1", id="high-top-p"
        ),
    ],
)
def test_load_model_profile_rejects_invalid_fields(
    field: str,
    value: object,
    expected_error: str,
    tmp_path: Path,
) -> None:
    fixture = ModelProfileTest(tmp_path)
    data = fixture.data()
    fixture.model(data)[field] = value

    assert expected_error in fixture.load_error(data, expected_error)


@pytest.mark.parametrize("field_name", ["schema_version", "model", "extra"])
def test_load_model_profile_rejects_unknown_and_missing_profile_fields(
    field_name: str, tmp_path: Path
) -> None:
    fixture = ModelProfileTest(tmp_path)
    data = fixture.data()
    if field_name == "extra":
        data["extra"] = True
        expected = "unknown fields: extra"
    else:
        data.pop(field_name)
        expected = f"lacks required fields: {field_name}"

    assert expected in fixture.load_error(data, expected)


@pytest.mark.parametrize(
    ("field_name", "expected"),
    [
        ("extra", "model has unknown fields: extra"),
        ("id", "model lacks required fields: id"),
        ("path", "model lacks required fields: path"),
        ("sha256", "model lacks required fields: sha256"),
        ("context_window", "model lacks required fields: context_window"),
        ("max_output_tokens", "model lacks required fields: max_output_tokens"),
        ("seed", "model lacks required fields: seed"),
        ("temperature", "model lacks required fields: temperature"),
        ("top_p", "model lacks required fields: top_p"),
    ],
)
def test_load_model_profile_rejects_unknown_and_missing_model_fields(
    field_name: str, expected: str, tmp_path: Path
) -> None:
    fixture = ModelProfileTest(tmp_path)
    data = fixture.data()
    model = fixture.model(data)
    if field_name == "extra":
        model["extra"] = True
    else:
        model.pop(field_name)

    assert expected in fixture.load_error(data, expected)


@pytest.mark.parametrize("kind", ["missing", "non-regular"])
def test_load_model_profile_rejects_a_non_regular_weights_path(
    kind: str, tmp_path: Path
) -> None:
    fixture = ModelProfileTest(tmp_path)
    data = fixture.data()
    model_path = tmp_path / "missing.gguf"
    if kind == "non-regular":
        model_path = tmp_path / "weights-dir"
        model_path.mkdir()
    fixture.model(data)["path"] = str(model_path)

    assert "must be a regular file" in fixture.load_error(data, "regular file")


def test_load_model_profile_rejects_a_weights_digest_mismatch(tmp_path: Path) -> None:
    fixture = ModelProfileTest(tmp_path)
    data = fixture.data()
    fixture.model(data)["path"] = str(fixture.other_weights)

    assert "sha256 mismatch" in fixture.load_error(data, "sha256 mismatch")


@pytest.mark.parametrize(
    ("field", "value", "expected_error"),
    [
        pytest.param("schema_version", 2, "schema_version must be 1", id="schema-two"),
        pytest.param(
            "schema_version",
            "1",
            "schema_version must be an integer",
            id="schema-string",
        ),
        pytest.param("model", [], "model must be an object", id="model-array"),
    ],
)
def test_load_model_profile_rejects_schema_and_container_types(
    field: str,
    value: object,
    expected_error: str,
    tmp_path: Path,
) -> None:
    fixture = ModelProfileTest(tmp_path)
    data = fixture.data()
    data[field] = value

    assert expected_error in fixture.load_error(data, expected_error)


def test_the_legacy_host_adapter_is_removed() -> None:
    assert not hasattr(model_profile_module, "model_profile_from_host")


def _generated_model(output: Path) -> dict[str, object]:
    data = cast("dict[str, object]", json.loads(output.read_text()))
    return cast("dict[str, object]", data["model"])


def test_generation_measures_the_weights_digest(tmp_path: Path) -> None:
    weights = tmp_path / "weights.gguf"
    weights.write_bytes(b"known model bytes\n")
    output = tmp_path / "profile.json"

    written = write_generated_model_profile(
        weights,
        output,
        model_id="custom-model",
        context_window=8192,
    )

    assert written == output
    assert (
        _generated_model(output)["sha256"]
        == hashlib.sha256(b"known model bytes\n").hexdigest()
    )


def test_generation_uses_documented_sampling_defaults(tmp_path: Path) -> None:
    weights = tmp_path / "weights.gguf"
    weights.write_bytes(b"model weights\n")
    output = tmp_path / "profile.json"

    write_generated_model_profile(
        weights,
        output,
        model_id="custom-model",
        context_window=8192,
    )

    assert _generated_model(output) == {
        "id": "custom-model",
        "path": str(weights),
        "sha256": hashlib.sha256(b"model weights\n").hexdigest(),
        "context_window": 8192,
        "max_output_tokens": 4096,
        "seed": 1,
        "temperature": 0.0,
        "top_p": 1.0,
        "top_k": 0,
        "thinking": "off",
    }


def test_an_expected_digest_mismatch_preserves_the_output(tmp_path: Path) -> None:
    weights = tmp_path / "weights.gguf"
    weights.write_bytes(b"model weights\n")
    output = tmp_path / "profile.json"
    output.write_bytes(b"sentinel output\n")

    with pytest.raises(ValueError, match=r"model\.sha256 mismatch"):
        write_generated_model_profile(
            weights,
            output,
            model_id="custom-model",
            context_window=8192,
            expected_sha256="0" * 64,
        )

    assert output.read_bytes() == b"sentinel output\n"


def test_generation_supports_a_non_qwen_model(tmp_path: Path) -> None:
    weights = tmp_path / "weights.gguf"
    weights.write_bytes(b"llama weights\n")
    output = tmp_path / "profile.json"

    write_generated_model_profile(
        weights,
        output,
        model_id="llama-3.3-70b",
        context_window=65536,
        max_output_tokens=2048,
        seed=42,
        temperature=0.6,
        top_p=0.95,
    )

    model = _generated_model(output)
    assert model == {
        "id": "llama-3.3-70b",
        "path": str(weights),
        "sha256": hashlib.sha256(b"llama weights\n").hexdigest(),
        "context_window": 65536,
        "max_output_tokens": 2048,
        "seed": 42,
        "temperature": 0.6,
        "top_p": 0.95,
        "top_k": 0,
        "thinking": "off",
    }
    assert "qwen" not in output.read_text().lower()
    assert 32768 not in model.values()
