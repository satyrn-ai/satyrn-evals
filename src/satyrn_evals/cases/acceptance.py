"""Ordered public acceptance steps and the canonical manifest that carries them."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

MANIFEST_SCHEMA_VERSION: int = 1
"""The schema version of the ordered acceptance manifest."""

MANIFEST_FILENAME: str = "acceptance-manifest.json"
"""The manifest file name below the trial artifacts and sequence directory."""


@dataclass(frozen=True)
class AcceptanceStep:
    """One approved public acceptance step for one prompt index."""

    file: str
    command: tuple[str, ...]
    sha256: str


def manifest_document(steps: Sequence[AcceptanceStep]) -> dict[str, object]:
    """Return the ordered manifest document for one case."""
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "steps": [
            {
                "file": step.file,
                "sha256": step.sha256,
                "command": list(step.command),
            }
            for step in steps
        ],
    }


def manifest_bytes(steps: Sequence[AcceptanceStep]) -> bytes:
    """Return the canonical manifest bytes written outside the agent workspace."""
    return (json.dumps(manifest_document(steps), indent=2) + "\n").encode()


def manifest_sha256(steps: Sequence[AcceptanceStep]) -> str:
    """Return the approved digest of the canonical ordered manifest."""
    return hashlib.sha256(manifest_bytes(steps)).hexdigest()
