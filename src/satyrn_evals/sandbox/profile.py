"""Provider-neutral profile inputs and canonical profile persistence."""

from __future__ import annotations

import hashlib
import json
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from satyrn_evals.runtime.json import JsonValue


AGENT_BIN_DIRECTORY: str = "bin"
"""The scratch directory that the agent PATH exposes to shell commands."""


@dataclass(frozen=True)
class ProfileRequest:
    phase: Literal["agent", "verifier", "application", "inference"]
    trial_root: Path
    workspace: Path
    verifier_root: Path | None
    scratch_root: Path
    pi_state: Path | None
    inference_port: int | None
    hardware: bool
    toolchains: tuple[str, ...] = ()
    model_path: Path | None = None
    """The selected weights path for an inference profile.

    Real inference requires the selected weights here. A model-free
    inference-engine profile, such as the fixture proof, omits them.
    """
    application_port: int | None = None
    gpu_device: str | None = None
    """The selected Linux NVIDIA device node, such as /dev/nvidia5."""


def require_toolchains(
    request: ProfileRequest,
    default: tuple[str, ...],
    host_toolchains: dict[str, tuple[Path, ...]],
) -> tuple[str, ...]:
    """Return the declared toolchain names, or the phase default."""
    names = request.toolchains or default
    for name in names:
        if name not in host_toolchains:
            raise ValueError(f"Unknown toolchain in declaration: {name}")
    return names


def agent_toolchains(
    request: ProfileRequest,
    host_toolchains: dict[str, tuple[Path, ...]],
) -> tuple[str, ...]:
    """Return the agent toolchains, including the runtime that Pi needs."""
    names = require_toolchains(request, ("pi", "python", "shell"), host_toolchains)
    if "pi" in names and "node" in host_toolchains and "node" not in names:
        names = (*names, "node")
    return names


@dataclass(frozen=True)
class PreflightResult:
    version: str
    package_revision: str
    capabilities: tuple[str, ...]


def write_profile(profile: dict[str, JsonValue], destination: Path) -> str:
    """Write canonical profile JSON and return its content digest."""
    content = (json.dumps(profile, indent=2, sort_keys=True) + "\n").encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def require_profile_output_alias_free(
    output: Path, inputs: Iterable[tuple[str, Path]]
) -> None:
    """Refuse an output path that resolves to any named input path."""
    resolved_output = output.resolve()
    for label, input_path in inputs:
        if resolved_output == input_path.resolve():
            raise ValueError(f"output must not replace the {label} file: {input_path}")


def write_profile_atomically(
    profile: dict[str, JsonValue],
    output: Path,
    *,
    write: Callable[[dict[str, JsonValue], Path], str] = write_profile,
) -> None:
    """Write one profile atomically and preserve an existing output mode."""
    output.parent.mkdir(parents=True, exist_ok=True)
    existing_mode = stat.S_IMODE(output.stat().st_mode) if output.exists() else None
    with tempfile.TemporaryDirectory(
        dir=output.parent, prefix=f".{output.name}."
    ) as directory:
        temporary = Path(directory) / output.name
        write(profile, temporary)
        if existing_mode is not None:
            temporary.chmod(existing_mode)
        temporary.replace(output)
