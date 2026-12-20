"""Read the devenv toolchain fragment and write a schema version 2 host profile."""

from __future__ import annotations

import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from satyrn_evals.runtime.json import read_json
from satyrn_evals.sandbox import pinned
from satyrn_evals.sandbox.agent import PI_AGENT, require_pi_version
from satyrn_evals.sandbox.contract import HOST_PROFILE_SCHEMA_VERSION, file_sha256
from satyrn_evals.sandbox.fields import (
    require_int,
    require_object,
    require_string,
)
from satyrn_evals.sandbox.profile import write_profile

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue

FRAGMENT_ENV: str = "SATYRN_DEVENV_TOOLCHAIN"
"""The environment variable that holds the absolute toolchain fragment path."""

GRADER_VENV_ENV: str = "SATYRN_GRADER_VENV"
"""The environment variable that holds the absolute grader environment path."""

_FRAGMENT_SCHEMA_VERSION: int = 1
_FRAGMENT_FIELDS: frozenset[str] = frozenset(
    {
        "schema_version",
        "platform",
        "revisions",
        "inference_executable",
        "toolchain_paths",
    }
)
_REVISION_FIELDS: frozenset[str] = frozenset({"pi", "nono", "inference"})
_REQUIRED_TOOLCHAINS: frozenset[str] = frozenset({"pi", "python", "llama.cpp", "shell"})
_SUPPORTED_TOOLCHAINS: frozenset[str] = _REQUIRED_TOOLCHAINS | {"node"}


class ToolchainFragmentError(ValueError):
    """The devenv toolchain fragment is absent, malformed, or mismatched."""


@dataclass(frozen=True)
class ToolchainFragment:
    """The validated paths and revisions from the devenv toolchain fragment."""

    platform: str
    revisions: dict[str, str]
    inference_executable: Path
    toolchain_paths: dict[str, tuple[Path, ...]]


def _exact_fields(
    raw: dict[str, JsonValue],
    field: str,
    *,
    required: frozenset[str],
    supported: frozenset[str],
) -> None:
    keys = set(raw)
    unknown = sorted(keys - supported)
    if unknown:
        raise ToolchainFragmentError(
            f"{field} has unknown fields: {', '.join(unknown)}"
        )
    missing = sorted(required - keys)
    if missing:
        raise ToolchainFragmentError(
            f"{field} lacks required fields: {', '.join(missing)}"
        )


def _absolute_path(value: JsonValue, field: str) -> Path:
    path = Path(require_string(value, field))
    if not path.is_absolute():
        raise ToolchainFragmentError(f"{field} must be absolute: {path}")
    return path


def _executable_file(path: Path, field: str) -> None:
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ToolchainFragmentError(f"{field} must be an executable file: {path}")


def _read_fragment(path: Path) -> dict[str, JsonValue]:
    try:
        raw = read_json(path)
    except (OSError, ValueError) as error:
        raise ToolchainFragmentError(
            f"Cannot read the toolchain fragment {path}: {error}"
        ) from error
    return require_object(raw, f"toolchain fragment {path}")


def _parse_revisions(value: JsonValue) -> dict[str, str]:
    raw = require_object(value, "revisions")
    _exact_fields(
        raw,
        "revisions",
        required=_REVISION_FIELDS,
        supported=_REVISION_FIELDS,
    )
    return {
        name: require_string(field, f"revisions.{name}") for name, field in raw.items()
    }


def _llama_cpp_revision() -> str:
    block = pinned.pinned_block("llama_cpp")
    version = pinned.pinned_string(block, "version")
    commit = pinned.pinned_string(block, "source_commit")
    return f"{version}+{commit}"


def _require_pinned_revisions(revisions: dict[str, str]) -> None:
    expected: dict[str, str] = {
        "pi": PI_AGENT.version,
        "nono": pinned.pinned_string(pinned.pinned_block("nono-py"), "version"),
        "inference": _llama_cpp_revision(),
    }
    for name, pinned_value in expected.items():
        actual = revisions[name]
        if actual != pinned_value:
            raise ToolchainFragmentError(
                f"Toolchain fragment revisions.{name} must be "
                f"{pinned_value}, not {actual}"
            )


def _parse_toolchain_paths(value: JsonValue) -> dict[str, tuple[Path, ...]]:
    raw = require_object(value, "toolchain_paths")
    _exact_fields(
        raw,
        "toolchain_paths",
        required=_REQUIRED_TOOLCHAINS,
        supported=_SUPPORTED_TOOLCHAINS,
    )
    paths: dict[str, tuple[Path, ...]] = {}
    for name, entries in raw.items():
        if not isinstance(entries, list) or not entries:
            raise ToolchainFragmentError(
                f"toolchain_paths.{name} must be a non-empty array"
            )
        paths[name] = tuple(
            _absolute_path(entry, f"toolchain_paths.{name}") for entry in entries
        )
    return paths


def load_toolchain_fragment(path: Path) -> ToolchainFragment:
    """Read and validate the devenv toolchain fragment at one path."""
    raw = _read_fragment(path)
    _exact_fields(
        raw,
        "toolchain fragment",
        required=_FRAGMENT_FIELDS,
        supported=_FRAGMENT_FIELDS,
    )
    if require_int(raw["schema_version"], "schema_version") != _FRAGMENT_SCHEMA_VERSION:
        raise ToolchainFragmentError(
            "schema_version must be 1 for a toolchain fragment"
        )
    platform = require_string(raw["platform"], "platform")
    revisions = _parse_revisions(raw["revisions"])
    _require_pinned_revisions(revisions)
    inference_executable = _absolute_path(
        raw["inference_executable"], "inference_executable"
    )
    _executable_file(inference_executable, "inference_executable")
    toolchain_paths = _parse_toolchain_paths(raw["toolchain_paths"])
    _executable_file(toolchain_paths["pi"][0], "toolchain_paths.pi")
    return ToolchainFragment(
        platform=platform,
        revisions=revisions,
        inference_executable=inference_executable,
        toolchain_paths=toolchain_paths,
    )


def _grader_python_paths() -> tuple[Path, Path, Path]:
    value = os.environ.get(GRADER_VENV_ENV)
    if value is None or not value:
        raise ValueError(f"{GRADER_VENV_ENV} must name the devenv grader environment")
    venv = Path(value)
    if not venv.is_absolute():
        raise ValueError(f"{GRADER_VENV_ENV} must be an absolute path: {venv}")
    python = venv / "bin" / "python"
    if not python.is_file() or not os.access(python, os.X_OK):
        raise ValueError(
            f"The grader environment lacks an executable bin/python: {python}"
        )
    pyvenv_cfg = venv / "pyvenv.cfg"
    if not pyvenv_cfg.is_file():
        raise ValueError(
            f"The grader environment lacks the pyvenv.cfg file: {pyvenv_cfg}"
        )
    site_packages = venv / "lib" / "python3.14" / "site-packages"
    if not site_packages.is_dir():
        raise ValueError(
            "The grader environment lacks the Python site-packages directory: "
            f"{site_packages}"
        )
    return python, pyvenv_cfg, site_packages


def _write_profile_atomically(profile: dict[str, JsonValue], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    existing_mode = stat.S_IMODE(output.stat().st_mode) if output.exists() else None
    with tempfile.TemporaryDirectory(
        dir=output.parent, prefix=f".{output.name}."
    ) as directory:
        temporary = Path(directory) / output.name
        write_profile(profile, temporary)
        if existing_mode is not None:
            temporary.chmod(existing_mode)
        temporary.replace(output)


def write_generated_host_profile(
    fragment_path: Path, model_path: Path, output: Path
) -> Path:
    """Validate the fragment, grader environment, and model, then write."""
    fragment = load_toolchain_fragment(fragment_path)
    require_pi_version(fragment.toolchain_paths["pi"][0])
    grader_python, pyvenv_cfg, site_packages = _grader_python_paths()
    if not model_path.is_absolute():
        raise ValueError(f"model_path must be absolute: {model_path}")
    if not model_path.is_file():
        raise ValueError(f"model_path must be a regular file: {model_path}")
    inputs: list[tuple[str, Path]] = [
        ("model_path", model_path),
        ("fragment", fragment_path),
        ("SOURCE.json", pinned.SOURCE_PATH),
        ("grader python", grader_python),
        ("grader pyvenv.cfg", pyvenv_cfg),
        ("inference_executable", fragment.inference_executable),
    ]
    for name, paths in fragment.toolchain_paths.items():
        inputs.extend(
            (f"toolchain_paths.{name}", path) for path in paths if path.is_file()
        )
    resolved_output = output.resolve()
    for label, input_path in inputs:
        if resolved_output == input_path.resolve():
            raise ValueError(f"output must not replace the {label} file: {input_path}")
    digest = file_sha256(model_path)
    pin = pinned.model_pin()
    if digest != pin.sha256:
        raise ValueError(
            f"Model digest {digest} does not match the pinned model digest "
            f"{pin.sha256} for {pin.id}"
        )
    python_paths: list[JsonValue] = [
        str(grader_python),
        str(pyvenv_cfg),
        str(site_packages),
        *[str(path) for path in fragment.toolchain_paths["python"]],
    ]
    toolchain_paths: dict[str, JsonValue] = {
        name: [str(path) for path in paths]
        for name, paths in fragment.toolchain_paths.items()
    }
    toolchain_paths["python"] = python_paths
    profile: dict[str, JsonValue] = {
        "schema_version": HOST_PROFILE_SCHEMA_VERSION,
        "providers": {"nono": {"package_revision": fragment.revisions["nono"]}},
        "inference_executable": str(fragment.inference_executable),
        "inference_package_revision": fragment.revisions["inference"],
        "model_path": str(model_path),
        "model_sha256": digest,
        "toolchain_paths": toolchain_paths,
    }
    _write_profile_atomically(profile, output)
    return output
