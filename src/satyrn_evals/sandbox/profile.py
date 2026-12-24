"""Provider-neutral profile inputs and canonical profile persistence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.runtime.json import JsonValue


AGENT_BIN_DIRECTORY: str = "bin"
"""The scratch directory that the agent PATH exposes to shell commands."""


@dataclass(frozen=True)
class ProfileRequest:
    phase: Literal["agent", "verifier", "inference"]
    trial_root: Path
    workspace: Path
    verifier_root: Path | None
    scratch_root: Path
    pi_state: Path | None
    inference_port: int | None
    hardware: bool
    toolchains: tuple[str, ...] = ()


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
