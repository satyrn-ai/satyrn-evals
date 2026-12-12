"""Write sanitized provider qualification evidence."""

from __future__ import annotations

import hashlib
import json
import platform
from pathlib import Path

from satyrn_sandbox.contract import HostProfile
from satyrn_sandbox.provider import SandboxProvider


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def write_qualification(
    output: Path,
    kind: str,
    provider_name: str,
    provider: SandboxProvider,
    host: HostProfile,
    host_path: Path,
    records: list[dict],
    profiles: dict[str, str] | None = None,
) -> None:
    document = {
        "schema_version": 2,
        "kind": kind,
        "provider": provider_name,
        "package_revision": provider.package_revision(),
        "inference_package_revision": host.inference_package_revision,
        "host_profile_sha256": sha256(host_path.read_bytes()),
        "platform": platform.system().lower(),
        "architecture": platform.machine(),
        "profiles": profiles or {},
        "overall_status": "passed" if records and all(
            record["status"] == "passed" for record in records
        ) else "failed",
        "records": records,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, indent=2) + "\n")
