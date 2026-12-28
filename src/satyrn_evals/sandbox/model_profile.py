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
from satyrn_evals.sandbox.pinned import SOURCE_PATH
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
        "top_k",
        "thinking",
    }
)
_REQUIRED_MODEL_FIELDS: frozenset[str] = _MODEL_FIELDS - {"top_k", "thinking"}
THINKING_LEVELS: tuple[str, ...] = ("off", "low", "medium", "high", "max")
_PROFILE_FIELDS: frozenset[str] = frozenset({"schema_version", "model"})
_DIGEST_RE = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class ModelSettings:
    """The model and the sampling that every phase serves."""

    id: str
    """The served model id. Pi adds its provider prefix to this id."""

    sha256: str
    """The digest of the selected weights.

    A schema version 1 model profile names it.
    """

    context_window: int
    """The context window that the inference server serves."""

    max_output_tokens: int
    """The output limit that one chat request asks for by default."""

    seed: int
    """The sampling seed that the server and every request use."""

    temperature: float
    """The sampling temperature that every request uses."""

    top_p: float
    """The nucleus sampling value that every request uses."""

    top_k: int = 0
    """The top-k sampling limit that every request uses."""

    thinking: str = "off"
    """The thinking level that the trial requests."""

    def chat_payload(
        self,
        messages: list[JsonValue],
        *,
        max_tokens: int | None = None,
        chat_template_kwargs: dict[str, JsonValue] | None = None,
    ) -> dict[str, JsonValue]:
        """Return one deterministic chat completion request for these settings."""
        payload: dict[str, JsonValue] = {
            "model": self.id,
            "messages": messages,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "max_tokens": self.max_output_tokens if max_tokens is None else max_tokens,
            "seed": self.seed,
        }
        if chat_template_kwargs is not None:
            payload["chat_template_kwargs"] = chat_template_kwargs
        return payload

    def server_arguments(self) -> tuple[str, ...]:
        """Return the model arguments of the inference server."""
        return (
            "--ctx-size",
            str(self.context_window),
            "--seed",
            str(self.seed),
            "--alias",
            self.id,
        )


@dataclass(frozen=True)
class ModelProfile:
    """One validated model profile with its exact source bytes identified."""

    settings: ModelSettings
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


def _digest(value: JsonValue, field: str = "model.sha256") -> str:
    digest = require_string(value, field)
    if not _DIGEST_RE.fullmatch(digest):
        raise ValueError(f"{field} must contain 64 lowercase hexadecimal digits")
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


def _top_k(value: JsonValue) -> int:
    number = require_int(value, "model.top_k")
    if number < 0:
        raise ValueError("model.top_k must be a non-negative integer")
    return number


def _thinking(value: JsonValue) -> str:
    text = require_string(value, "model.thinking")
    if text not in THINKING_LEVELS:
        allowed = ", ".join(THINKING_LEVELS)
        raise ValueError(f"model.thinking must be one of: {allowed}")
    return text


def _parse_model(raw: JsonValue) -> ModelSettings:
    model = require_object(raw, "model")
    keys = set(model)
    unknown = sorted(keys - _MODEL_FIELDS)
    if unknown:
        raise ValueError(f"model has unknown fields: {', '.join(unknown)}")
    missing = sorted(_REQUIRED_MODEL_FIELDS - keys)
    if missing:
        raise ValueError(f"model lacks required fields: {', '.join(missing)}")
    return ModelSettings(
        id=_model_id(model["id"]),
        sha256=_digest(model["sha256"]),
        context_window=_positive_int(model["context_window"], "model.context_window"),
        max_output_tokens=_positive_int(
            model["max_output_tokens"], "model.max_output_tokens"
        ),
        seed=_non_negative_int(model["seed"], "model.seed"),
        temperature=_temperature(model["temperature"]),
        top_p=_top_p(model["top_p"]),
        top_k=_top_k(model.get("top_k", 0)),
        thinking=_thinking(model.get("thinking", "off")),
    )


def require_weights_digest(settings: ModelSettings, path: Path) -> None:
    """Refuse weights whose SHA-256 differs from the selected digest."""
    actual = file_sha256(path)
    if actual != settings.sha256:
        raise ValueError(
            f"model.sha256 mismatch: expected {settings.sha256}, got {actual}"
        )


def _profile_payload(settings: ModelSettings, path: Path) -> dict[str, JsonValue]:
    return {
        "schema_version": PROFILE_SCHEMA_VERSION,
        "model": {
            "id": settings.id,
            "path": str(path),
            "sha256": settings.sha256,
            "context_window": settings.context_window,
            "max_output_tokens": settings.max_output_tokens,
            "seed": settings.seed,
            "temperature": settings.temperature,
            "top_p": settings.top_p,
            "top_k": settings.top_k,
            "thinking": settings.thinking,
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
    settings = _parse_model(raw["model"])
    model_path = _model_path(require_object(raw["model"], "model")["path"])
    require_weights_digest(settings, model_path)
    return ModelProfile(
        settings=settings,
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
    top_k: int = 0,
    thinking: str = "off",
    expected_sha256: str | None = None,
) -> Path:
    """Measure the supplied weights and atomically write their model profile."""
    valid_id = _model_id(model_id)
    context = _positive_int(context_window, "model.context_window")
    output_limit = _positive_int(max_output_tokens, "model.max_output_tokens")
    sampling_seed = _non_negative_int(seed, "model.seed")
    sampling_temperature = _temperature(temperature)
    sampling_top_p = _top_p(top_p)
    sampling_top_k = _top_k(top_k)
    sampling_thinking = _thinking(thinking)
    path = _model_path(str(model_path))
    require_profile_output_alias_free(
        output, [("model_path", path), ("SOURCE.json", SOURCE_PATH)]
    )
    measured = file_sha256(path)
    if expected_sha256 is not None:
        expected = _digest(expected_sha256, "expected_sha256")
        if measured != expected:
            raise ValueError(
                f"model.sha256 mismatch: expected {expected}, got {measured}"
            )
    selected = ModelSettings(
        id=valid_id,
        sha256=measured,
        context_window=context,
        max_output_tokens=output_limit,
        seed=sampling_seed,
        temperature=sampling_temperature,
        top_p=sampling_top_p,
        top_k=sampling_top_k,
        thinking=sampling_thinking,
    )
    write_profile_atomically(_profile_payload(selected, path), output)
    return output
