"""Run provider-neutral behavior and hardware qualification."""

from __future__ import annotations

import argparse
import asyncio
import io
import os
import unittest
from pathlib import Path

from satyrn_sandbox.contract import HostProfile, load_host_profile
from satyrn_sandbox.evidence import sha256, write_qualification
from satyrn_sandbox.hardware import qualify_hardware
from satyrn_sandbox.provider import create_provider


class _RecordingResult(unittest.TextTestResult):
    def __init__(self, stream) -> None:
        super().__init__(stream, descriptions=True, verbosity=2)
        self.behaviors: list[dict] = []
        self.profiles: dict[str, str] = {}

    def _record(self, test, status: str, observed: str) -> None:
        self.profiles.update(getattr(test, "profile_digests", {}))
        self.behaviors.append({
            "behavior": test._testMethodName,
            "status": status,
            "expected": "behavior passes",
            "observed": observed,
        })

    def addSuccess(self, test) -> None:
        super().addSuccess(test)
        self._record(test, "passed", "behavior passed")

    def addFailure(self, test, err) -> None:
        super().addFailure(test, err)
        self._record(test, "failed", err[0].__name__)

    def addError(self, test, err) -> None:
        super().addError(test, err)
        self._record(test, "failed", err[0].__name__)

    def addSkip(self, test, reason) -> None:
        super().addSkip(test, reason)
        self._record(test, "failed", "unexpected skip")


def qualify_behavior(
    provider_name: str,
    host: HostProfile,
    host_path: Path,
    output: Path,
) -> int:
    provider = create_provider(provider_name, host)
    provider.preflight()
    os.environ[f"SATYRN_REAL_{provider_name.upper()}"] = "1"
    os.environ["SATYRN_HOST_PROFILE"] = str(host_path.resolve())
    suite = unittest.defaultTestLoader.loadTestsFromName(
        f"tests.test_{provider_name}_integration"
    )
    stream = unittest.runner._WritelnDecorator(io.StringIO())
    result = _RecordingResult(stream)
    suite.run(result)
    digest = sha256(stream.getvalue().encode())
    records = [{
        "kind": f"{provider_name}-behavior",
        **record,
        "raw_artifact_sha256": digest,
    } for record in result.behaviors]
    suite_passed = result.wasSuccessful() and not result.skipped
    records.append({
        "kind": f"{provider_name}-suite-cleanup",
        "behavior": "all test processes cleaned",
        "status": "passed" if suite_passed else "failed",
        "expected": "no cleanup errors or unexpected skips",
        "observed": "unittest completed",
        "raw_artifact_sha256": digest,
    })
    write_qualification(
        output,
        f"{provider_name}-qualification",
        provider_name,
        provider,
        host,
        host_path,
        records,
        result.profiles,
    )
    return 0 if suite_passed else 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("behavior", "hardware"))
    parser.add_argument("--sandbox", required=True, choices=("fence", "nono"))
    parser.add_argument("--host-profile", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    host = load_host_profile(args.host_profile)
    if args.mode == "behavior":
        raise SystemExit(qualify_behavior(
            args.sandbox, host, args.host_profile, args.output
        ))
    raise SystemExit(asyncio.run(qualify_hardware(
        args.sandbox, host, args.host_profile, args.output
    )))


if __name__ == "__main__":
    main()
