"""Parse provider-neutral task capabilities and local host providers."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

ProviderName = Literal["fence", "nono"]


@dataclass(frozen=True)
class SandboxDeclaration:
    hardware: str
    network: str
    artifacts: tuple[str, ...]
    toolchains: tuple[str, ...]


@dataclass(frozen=True)
class FenceProviderConfig:
    executable: Path
    package_revision: str


@dataclass(frozen=True)
class NonoProviderConfig:
    package_revision: str


class ProviderConfigError(ValueError):
    """The selected provider is absent from the local host profile."""


@dataclass(frozen=True)
class HostProfile:
    providers: dict[str, FenceProviderConfig | NonoProviderConfig]
    inference_executable: Path
    inference_package_revision: str
    model_path: Path
    model_sha256: str
    toolchain_paths: dict[str, tuple[Path, ...]]

    def provider_config(
        self, name: ProviderName
    ) -> FenceProviderConfig | NonoProviderConfig:
        try:
            return self.providers[name]
        except KeyError as error:
            raise ProviderConfigError(
                f"Selected provider is absent from the host profile: {name}"
            ) from error


def _read_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def load_sandbox_declaration(task_path: Path) -> SandboxDeclaration:
    """Return the capabilities declared by public task schema version 2."""
    import jsonschema

    task = _read_object(task_path)
    schema = json.loads(files(__package__).joinpath("task.schema.json").read_text())
    try:
        jsonschema.validate(task, schema)
    except jsonschema.ValidationError as error:
        field = ".".join(str(part) for part in error.absolute_path) or "task"
        raise ValueError(f"Invalid task at {field}: {error.message}") from error
    sandbox = task["sandbox"]
    required = {"pi", "python", "llama.cpp"}
    if set(sandbox["toolchains"]) != required:
        raise ValueError("sandbox.toolchains must contain pi, python, and llama.cpp")
    return SandboxDeclaration(
        hardware=sandbox["hardware"],
        network=sandbox["network"],
        artifacts=tuple(sandbox["artifacts"]),
        toolchains=tuple(sandbox["toolchains"]),
    )


def _absolute_path(value: Any, field: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty string")
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(f"{field} must be absolute: {value}")
    return path


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_providers(profile: dict) -> dict[str, FenceProviderConfig | NonoProviderConfig]:
    raw = profile.get("providers")
    if not isinstance(raw, dict) or not raw:
        raise ValueError("providers must be a non-empty object")
    if not set(raw) <= {"fence", "nono"}:
        raise ValueError("providers supports only fence and nono")
    providers: dict[str, FenceProviderConfig | NonoProviderConfig] = {}
    for name, value in raw.items():
        if not isinstance(value, dict):
            raise ValueError(f"providers.{name} must be an object")
        revision = _non_empty_string(
            value.get("package_revision"), f"providers.{name}.package_revision"
        )
        if name == "fence":
            if set(value) != {"executable", "package_revision"}:
                raise ValueError(
                    "providers.fence requires executable and package_revision only"
                )
            providers[name] = FenceProviderConfig(
                executable=_absolute_path(
                    value.get("executable"), "providers.fence.executable"
                ),
                package_revision=revision,
            )
        else:
            if set(value) != {"package_revision"}:
                raise ValueError("providers.nono requires package_revision only")
            providers[name] = NonoProviderConfig(package_revision=revision)
    return providers


def load_host_profile(profile_path: Path) -> HostProfile:
    """Load absolute host paths and reject model-content drift."""
    profile = _read_object(profile_path)
    if profile.get("schema_version") != 2:
        raise ValueError("schema_version must be 2 for a host profile")
    providers = _load_providers(profile)
    inference = _absolute_path(
        profile.get("inference_executable"), "inference_executable"
    )
    model = _absolute_path(profile.get("model_path"), "model_path")
    expected_digest = profile.get("model_sha256")
    if not isinstance(expected_digest, str) or not re.fullmatch(
        r"[0-9a-f]{64}", expected_digest
    ):
        raise ValueError("model_sha256 must contain 64 lowercase hexadecimal digits")
    actual_digest = _file_sha256(model)
    if actual_digest != expected_digest:
        raise ValueError(
            f"model_sha256 mismatch: expected {expected_digest}, got {actual_digest}"
        )
    raw_toolchains = profile.get("toolchain_paths")
    if not isinstance(raw_toolchains, dict):
        raise ValueError("toolchain_paths must be an object")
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
        inference_package_revision=_non_empty_string(
            profile.get("inference_package_revision"), "inference_package_revision"
        ),
        model_path=model,
        model_sha256=expected_digest,
        toolchain_paths=toolchains,
    )
