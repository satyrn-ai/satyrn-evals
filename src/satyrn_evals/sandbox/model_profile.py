"""Read schema version 1 model profiles and generate new profiles."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

from satyrn_evals.sandbox.contract import file_sha256
from satyrn_evals.sandbox.fields import (
    require_float,
    require_int,
    require_object,
    require_string,
)
from satyrn_evals.sandbox.pinned import SOURCE_PATH, ModelPin, model_pin
from satyrn_evals.sandbox.profile import (
    require_profile_output_alias_free,
    write_profile_atomically,
)

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue
    from satyrn_evals.sandbox.contract import HostProfile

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


def _require_weights_digest(pin: ModelPin, path: Path) -> None:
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
    _require_weights_digest(pin, model_path)
    return ModelProfile(
        pin=pin,
        path=model_path,
        source_path=path,
        profile_sha256=hashlib.sha256(profile_bytes).hexdigest(),
    )


def model_profile_from_host(host: HostProfile) -> ModelProfile:
    """Return the packaged model pin with the host profile's weights.

    This adapter keeps a schema version 2 host profile runnable until the
    schema version 3 host profile and the model-free case contract land. It
    combines the packaged sampling pin with the weights path and digest that
    the host profile names.

    It reads no model profile document. ``profile_sha256`` is therefore the
    empty string, which means "unavailable": the host profile bytes are not
    model-profile evidence. ``source_path`` keeps the host profile path only as
    a legacy origin for diagnostics. A genuine, non-empty model-profile digest
    is required once the schema version 5 run schema lands after Task 3.
    """
    return ModelProfile(
        pin=replace(model_pin(), sha256=host.model_sha256),
        path=host.model_path,
        source_path=host.source_path,
        profile_sha256="",
    )


def write_generated_model_profile(
    model_path: Path, output: Path, *, pin: ModelPin | None = None
) -> Path:
    """Validate one complete pin and atomically write its model profile."""
    selected = model_pin() if pin is None else pin
    _model_id(selected.id)
    _digest(selected.sha256)
    _positive_int(selected.context_window, "model.context_window")
    _positive_int(selected.max_output_tokens, "model.max_output_tokens")
    _non_negative_int(selected.seed, "model.seed")
    _temperature(selected.temperature)
    _top_p(selected.top_p)
    path = _model_path(str(model_path))
    require_profile_output_alias_free(
        output, [("model_path", path), ("SOURCE.json", SOURCE_PATH)]
    )
    _require_weights_digest(selected, path)
    write_profile_atomically(_profile_payload(selected, path), output)
    return output
