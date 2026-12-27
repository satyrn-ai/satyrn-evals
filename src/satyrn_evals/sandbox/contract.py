"""Parse provider-neutral host providers and typed JSON values."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.fields import (
    require_object,
    require_string,
)

ProviderName = Literal["nono"]

HOST_PROFILE_SCHEMA_VERSION: int = 3
_LEGACY_HOST_PROFILE_SCHEMA_VERSION: int = 2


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


def _read_object(path: Path) -> dict[str, JsonValue]:
    return require_object(read_json(path), str(path))


def _absolute_path(value: JsonValue, field: str) -> Path:
    path = Path(require_string(value, field))
    if not path.is_absolute():
        raise ValueError(f"{field} must be absolute: {path}")
    return path


def file_sha256(path: Path) -> str:
    """Return the SHA-256 digest of one file's bytes."""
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


def _reject_model_fields(profile: dict[str, JsonValue]) -> None:
    """Refuse model fields that belong to a model profile, not a host profile."""
    model_fields = sorted(field for field in profile if field.startswith("model_"))
    if model_fields:
        raise ValueError(
            "A schema version 3 host profile holds no model fields: "
            + ", ".join(model_fields)
        )


def load_host_profile(profile_path: Path) -> HostProfile:
    """Load absolute host paths and keep model selection out of the host profile."""
    profile = _read_object(profile_path)
    version = profile.get("schema_version")
    if version == _LEGACY_HOST_PROFILE_SCHEMA_VERSION:
        raise ValueError(
            "schema_version 2 is no longer supported; generate a schema version 3 "
            "host profile and a schema version 1 model profile"
        )
    if version != HOST_PROFILE_SCHEMA_VERSION:
        raise ValueError("schema_version must be 3 for a host profile")
    _reject_model_fields(profile)
    providers = _load_providers(profile)
    inference = _absolute_path(
        profile.get("inference_executable"), "inference_executable"
    )
    raw_toolchains = require_object(profile.get("toolchain_paths"), "toolchain_paths")
    required = {"pi", "python", "llama.cpp", "shell"}
    supported = required | {"node", "satyrn-agent"}
    if not required <= set(raw_toolchains) or not set(raw_toolchains) <= supported:
        raise ValueError(
            "toolchain_paths must contain pi, python, llama.cpp, and shell, "
            "and may add node or satyrn-agent"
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
        toolchain_paths=toolchains,
        source_path=profile_path,
    )
