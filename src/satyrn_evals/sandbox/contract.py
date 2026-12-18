"""Parse provider-neutral host providers and typed JSON values."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from satyrn_evals.runtime.json import JsonValue, read_json

ProviderName = Literal["nono"]

HOST_PROFILE_SCHEMA_VERSION: int = 2


@dataclass(frozen=True)
class NonoProviderConfig:
    package_revision: str


class ProviderConfigError(ValueError):
    """The selected provider is absent from the local host profile."""


@dataclass(frozen=True)
class HostProfile:
    providers: dict[str, NonoProviderConfig]
    inference_executable: Path
    inference_package_revision: str
    model_path: Path
    model_sha256: str
    toolchain_paths: dict[str, tuple[Path, ...]]
    source_path: Path
    """The file that the profile was read from. The trial hashes its bytes."""

    def provider_config(self, name: ProviderName) -> NonoProviderConfig:
        try:
            return self.providers[name]
        except KeyError as error:
            raise ProviderConfigError(
                f"Selected provider is absent from the host profile: {name}"
            ) from error


def require_int(value: JsonValue, field: str) -> int:
    """Return one JSON integer, or raise when the field holds another type."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError(f"{field} must be an integer")


def require_float(value: JsonValue, field: str) -> float:
    """Return one JSON number as a float, or raise for another type."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    raise ValueError(f"{field} must be a number")


def require_object(value: JsonValue, field: str) -> dict[str, JsonValue]:
    """Return one JSON object, or raise when the field holds another type."""
    if isinstance(value, dict):
        return value
    raise ValueError(f"{field} must be an object")


def require_string(value: JsonValue, field: str) -> str:
    """Return one non-empty JSON string, or raise for another type."""
    if isinstance(value, str) and value:
        return value
    raise ValueError(f"{field} must be a non-empty string")


def _read_object(path: Path) -> dict[str, JsonValue]:
    return require_object(read_json(path), str(path))


def _absolute_path(value: JsonValue, field: str) -> Path:
    path = Path(require_string(value, field))
    if not path.is_absolute():
        raise ValueError(f"{field} must be absolute: {path}")
    return path


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_providers(profile: dict[str, JsonValue]) -> dict[str, NonoProviderConfig]:
    raw = require_object(profile.get("providers"), "providers")
    if not raw:
        raise ValueError("providers must be a non-empty object")
    providers: dict[str, NonoProviderConfig] = {}
    for name, value in raw.items():
        if name != "nono":
            raise ValueError("providers supports only nono")
        section = require_object(value, f"providers.{name}")
        revision = require_string(
            section.get("package_revision"), f"providers.{name}.package_revision"
        )
        if set(section) != {"package_revision"}:
            raise ValueError("providers.nono requires package_revision only")
        providers[name] = NonoProviderConfig(package_revision=revision)
    return providers


def load_host_profile(profile_path: Path) -> HostProfile:
    """Load absolute host paths and reject model-content drift."""
    profile = _read_object(profile_path)
    if profile.get("schema_version") != HOST_PROFILE_SCHEMA_VERSION:
        raise ValueError("schema_version must be 2 for a host profile")
    providers = _load_providers(profile)
    inference = _absolute_path(
        profile.get("inference_executable"), "inference_executable"
    )
    model = _absolute_path(profile.get("model_path"), "model_path")
    expected_digest = require_string(profile.get("model_sha256"), "model_sha256")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
        raise ValueError("model_sha256 must contain 64 lowercase hexadecimal digits")
    actual_digest = _file_sha256(model)
    if actual_digest != expected_digest:
        raise ValueError(
            f"model_sha256 mismatch: expected {expected_digest}, got {actual_digest}"
        )
    raw_toolchains = require_object(profile.get("toolchain_paths"), "toolchain_paths")
    required = {"pi", "python", "llama.cpp", "shell"}
    supported = required | {"node"}
    if not required <= set(raw_toolchains) or not set(raw_toolchains) <= supported:
        raise ValueError(
            "toolchain_paths must contain pi, python, llama.cpp, and shell, "
            "and may add node"
        )
    toolchains: dict[str, tuple[Path, ...]] = {}
    for name, values in raw_toolchains.items():
        if not isinstance(values, list) or not values:
            raise ValueError(f"toolchain_paths.{name} must be a non-empty array")
        toolchains[name] = tuple(
            _absolute_path(value, f"toolchain_paths.{name}") for value in values
        )
    return HostProfile(
        providers=providers,
        inference_executable=inference,
        inference_package_revision=require_string(
            profile.get("inference_package_revision"), "inference_package_revision"
        ),
        model_path=model,
        model_sha256=expected_digest,
        toolchain_paths=toolchains,
        source_path=profile_path,
    )
