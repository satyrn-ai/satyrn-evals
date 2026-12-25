"""Read schema version 1 model profiles and generate new profiles."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from satyrn_evals.sandbox.contract import file_sha256
from satyrn_evals.sandbox.fields import (
    require_float,
    require_int,
    require_object,
    require_string,
)
from satyrn_evals.sandbox.pinned import SOURCE_PATH, ModelPin
from satyrn_evals.sandbox.profile import (
    require_profile_output_alias_free,
    write_profile_atomically,
)

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue

PROFILE_SCHEMA_VERSION: int = 1
_MODEL_FIELDS: frozenset[str] = frozenset(
    {
        "id",
        "path",
        "sha256",
        "context_window",
        "max_output_tokens",
        "seed",
        "temperature",
        "top_p",
    }
)
_PROFILE_FIELDS: frozenset[str] = frozenset({"schema_version", "model"})
_DIGEST_RE = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class ModelProfile:
    """One validated model profile with its exact source bytes identified."""

    pin: ModelPin
    path: Path
    source_path: Path
    profile_sha256: str


def _exact_fields(
    raw: dict[str, JsonValue],
    field: str,
    *,
    required: frozenset[str],
) -> None:
    keys = set(raw)
    unknown = sorted(keys - required)
    if unknown:
        raise ValueError(f"{field} has unknown fields: {', '.join(unknown)}")
    missing = sorted(required - keys)
    if missing:
        raise ValueError(f"{field} lacks required fields: {', '.join(missing)}")


def _model_id(value: JsonValue) -> str:
    text = require_string(value, "model.id")
    if any(
        character.isspace() or character.isprintable() is False for character in text
    ):
        raise ValueError("model.id must contain no whitespace or control characters")
    return text


def _model_path(value: JsonValue) -> Path:
    path = Path(require_string(value, "model.path"))
    if not path.is_absolute():
        raise ValueError(f"model.path must be absolute: {path}")
    if not path.is_file():
        raise ValueError(f"model.path must be a regular file: {path}")
    return path


def _digest(value: JsonValue) -> str:
    digest = require_string(value, "model.sha256")
    if not _DIGEST_RE.fullmatch(digest):
        raise ValueError("model.sha256 must contain 64 lowercase hexadecimal digits")
    return digest


def _positive_int(value: JsonValue, field: str) -> int:
    number = require_int(value, field)
    if number < 1:
        raise ValueError(f"{field} must be a positive integer")
    return number


def _non_negative_int(value: JsonValue, field: str) -> int:
    number = require_int(value, field)
    if number < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return number


def _temperature(value: JsonValue) -> float:
    number = require_float(value, "model.temperature")
    if not math.isfinite(number) or number < 0:
        raise ValueError("model.temperature must be finite and non-negative")
    return number


def _top_p(value: JsonValue) -> float:
    number = require_float(value, "model.top_p")
    if not (0 < number <= 1):
        raise ValueError("model.top_p must be greater than 0 and at most 1")
    return number


def _parse_model(raw: JsonValue) -> ModelPin:
    model = require_object(raw, "model")
    _exact_fields(model, "model", required=_MODEL_FIELDS)
    return ModelPin(
        id=_model_id(model["id"]),
        sha256=_digest(model["sha256"]),
        context_window=_positive_int(model["context_window"], "model.context_window"),
        max_output_tokens=_positive_int(
            model["max_output_tokens"], "model.max_output_tokens"
        ),
        seed=_non_negative_int(model["seed"], "model.seed"),
        temperature=_temperature(model["temperature"]),
        top_p=_top_p(model["top_p"]),
    )


def require_weights_digest(pin: ModelPin, path: Path) -> None:
    """Refuse weights whose SHA-256 differs from the pinned digest."""
    actual = file_sha256(path)
    if actual != pin.sha256:
        raise ValueError(f"model.sha256 mismatch: expected {pin.sha256}, got {actual}")


def _profile_payload(pin: ModelPin, path: Path) -> dict[str, JsonValue]:
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "model": {
            "id": pin.id,
            "path": str(path),
            "sha256": pin.sha256,
            "context_window": pin.context_window,
            "max_output_tokens": pin.max_output_tokens,
            "seed": pin.seed,
            "temperature": pin.temperature,
            "top_p": pin.top_p,
        },
    }


def load_model_profile(path: Path) -> ModelProfile:
    """Load a schema version 1 model profile and verify its weights."""
    profile_bytes = path.read_bytes()
    raw = require_object(
        cast("JsonValue", json.loads(profile_bytes)),
        f"model profile {path}",
    )
    _exact_fields(raw, "model profile", required=_PROFILE_FIELDS)
    if require_int(raw["schema_version"], "schema_version") != PROFILE_SCHEMA_VERSION:
        raise ValueError("schema_version must be 1 for a model profile")
    pin = _parse_model(raw["model"])
    model_path = _model_path(require_object(raw["model"], "model")["path"])
    require_weights_digest(pin, model_path)
    return ModelProfile(
        pin=pin,
        path=model_path,
        source_path=path,
        profile_sha256=hashlib.sha256(profile_bytes).hexdigest(),
    )


def write_generated_model_profile(  # noqa: PLR0913 - one profile names every setting
    model_path: Path,
    output: Path,
    *,
    model_id: str,
    context_window: int,
    max_output_tokens: int = 4096,
    seed: int = 1,
    temperature: float = 0.0,
    top_p: float = 1.0,
    expected_sha256: str | None = None,
) -> Path:
    """Measure the supplied weights and atomically write their model profile."""
    valid_id = _model_id(model_id)
    context = _positive_int(context_window, "model.context_window")
    output_limit = _positive_int(max_output_tokens, "model.max_output_tokens")
    sampling_seed = _non_negative_int(seed, "model.seed")
    sampling_temperature = _temperature(temperature)
    sampling_top_p = _top_p(top_p)
    path = _model_path(str(model_path))
    require_profile_output_alias_free(
        output, [("model_path", path), ("SOURCE.json", SOURCE_PATH)]
    )
    measured = file_sha256(path)
    if expected_sha256 is not None:
        expected = _digest(expected_sha256)
        if measured != expected:
            raise ValueError(
                f"model.sha256 mismatch: expected {expected}, got {measured}"
            )
    selected = ModelPin(
        id=valid_id,
        sha256=measured,
        context_window=context,
        max_output_tokens=output_limit,
        seed=sampling_seed,
        temperature=sampling_temperature,
        top_p=sampling_top_p,
    )
    write_profile_atomically(_profile_payload(selected, path), output)
    return output
