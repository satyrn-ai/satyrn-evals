"""Provider-neutral profile inputs and canonical profile persistence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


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


@dataclass(frozen=True)
class PreflightResult:
    version: str
    package_revision: str
    capabilities: tuple[str, ...]


def write_profile(profile: dict, destination: Path) -> str:
    """Write canonical profile JSON and return its content digest."""
    content = (json.dumps(profile, indent=2, sort_keys=True) + "\n").encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    return hashlib.sha256(content).hexdigest()
