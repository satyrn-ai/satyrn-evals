"""Write sanitized provider qualification evidence."""

from __future__ import annotations

import hashlib
import json
import platform
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.runtime.json import JsonValue
    from satyrn_evals.sandbox.contract import HostProfile
    from satyrn_evals.sandbox.provider import SandboxProvider


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


QualificationStatus = Literal["passed", "failed"]
"""The one status of one qualification record set."""


def overall_status(records: list[JsonValue]) -> QualificationStatus:
    """Return the one status rule for a qualification.

    A qualification passes only when it recorded at least one behavior and
    every recorded behavior passed. The recorded status and the process exit
    code both read this rule, so they cannot disagree.
    """
    passed = bool(records) and all(
        isinstance(record, dict) and record.get("status") == "passed"
        for record in records
    )
    return "passed" if passed else "failed"


def write_qualification(  # noqa: PLR0913, PLR0917 - one record names its inputs
    output: Path,
    kind: str,
    provider_name: str,
    provider: SandboxProvider,
    host: HostProfile,
    host_path: Path,
    records: list[JsonValue],
    profiles: dict[str, str] | None = None,
) -> None:
    digests: dict[str, JsonValue] = {}
    if profiles is not None:
        digests.update(profiles)
    document: dict[str, JsonValue] = {
        "schema_version": 2,
        "kind": kind,
        "provider": provider_name,
        "package_revision": provider.package_revision(),
        "inference_package_revision": host.inference_package_revision,
        "host_profile_sha256": sha256(host_path.read_bytes()),
        "platform": platform.system().lower(),
        "architecture": platform.machine(),
        "profiles": digests,
        "overall_status": overall_status(records),
        "records": records,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, indent=2) + "\n")
