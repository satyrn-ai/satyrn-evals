"""Run real Fence and hardware qualification and write sanitized evidence."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import io
import json
import os
import platform
import socket
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

from satyrn_fence.contract import HostProfile, load_host_profile
from satyrn_fence.inference import LocalQwenServer, _http_request
from satyrn_fence.process import CommandRequest, FenceProcessRunner
from satyrn_fence.profile import ProfileRequest, build_profile, preflight, write_profile


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _common(host: HostProfile, host_path: Path) -> dict:
    return {
        "platform": platform.system().lower(),
        "architecture": platform.machine(),
        "fence_package_revision": host.provider_config("fence").package_revision,
        "inference_package_revision": host.inference_package_revision,
        "host_profile_sha256": _sha256(host_path.read_bytes()),
    }


def _write(output: Path, kind: str, host: HostProfile, host_path: Path, records: list[dict]) -> None:
    document = {
        "schema_version": 1,
        "kind": kind,
        **_common(host, host_path),
        "overall_status": "passed" if all(
            record["status"] == "passed" for record in records
        ) else "failed",
        "records": records,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, indent=2) + "\n")


class _RecordingResult(unittest.TextTestResult):
    def __init__(self, stream) -> None:
        super().__init__(stream, descriptions=True, verbosity=2)
        self.behaviors: list[dict] = []

    def _record(self, test, status: str, observed: str) -> None:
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


def qualify_fence(host: HostProfile, host_path: Path, output: Path) -> int:
    preflight(host)
    os.environ["SATYRN_REAL_FENCE"] = "1"
    os.environ["SATYRN_HOST_PROFILE"] = str(host_path.resolve())
    suite = unittest.defaultTestLoader.loadTestsFromName("tests.test_fence_integration")
    stream = unittest.runner._WritelnDecorator(io.StringIO())
    runner = _RecordingResult(stream)
    suite.run(runner)
    digest = _sha256(stream.getvalue().encode())
    records = [{
        "kind": "fence-behavior",
        **record,
        "raw_artifact_sha256": digest,
    } for record in runner.behaviors]
    records.append({
        "kind": "fence-suite-cleanup",
        "behavior": "all test processes cleaned",
        "status": "passed" if result_cleanup(runner) else "failed",
        "expected": "no cleanup errors",
        "observed": "unittest completed",
        "raw_artifact_sha256": digest,
    })
    _write(output, "fence-qualification", host, host_path, records)
    return 0 if runner.wasSuccessful() and not runner.skipped else 1


def result_cleanup(result: _RecordingResult) -> bool:
    return not any(
        getattr(test, "_satyrn_cleanup_error", False)
        for test, _ in [*result.failures, *result.errors]
    )


async def _probe(
    runner: FenceProcessRunner,
    python: Path,
    profile: Path,
    root: Path,
    code: str,
    argument: str | None = None,
) -> int:
    request = CommandRequest(
        argv=(str(python), "-c", code, *((argument,) if argument else ())),
        cwd=root,
        env={
            "PATH": str(python.parent) + ":/run/current-system/sw/bin",
            "HOME": str(root),
            "TMPDIR": str(root),
        },
        profile_path=profile,
        stdout_path=root / "probe.stdout",
        stderr_path=root / "probe.stderr",
        timeout_seconds=10,
    )
    result = await runner.run(request)
    return result.exit_code


async def qualify_hardware(host: HostProfile, host_path: Path, output: Path) -> int:
    records: list[dict] = []
    server = None
    with tempfile.TemporaryDirectory(prefix="satyrn-cuda-qualification-") as temporary:
        root = Path(temporary)
        workspace = root / "workspace"
        scratch = root / "scratch"
        pi_state = root / "pi"
        verifier = root / "verifier"
        for path in (workspace, scratch, pi_state, verifier):
            path.mkdir(parents=True)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        profile_path = root / "inference.json"
        profile_digest = write_profile(build_profile(ProfileRequest(
            phase="inference", trial_root=root, workspace=workspace,
            verifier_root=verifier, scratch_root=scratch,
            pi_state=None, inference_port=port, hardware=True,
        ), host), profile_path)
        runner = FenceProcessRunner(host.provider_config("fence").executable)
        runtime_log = root / "inference.stderr.log"
        try:
            server = await LocalQwenServer.start(
                host, runner, profile_path, root, port,
                ready_timeout_seconds=600,
            )
            evidence = "\n".join(
                line for line in server.offload_evidence.splitlines()
                if "offload" in line.lower() or "cuda0 model buffer" in line.lower()
            )
            records.append({
                "kind": "cuda-startup",
                "behavior": "local model starts with CUDA offload",
                "status": "passed",
                "expected": "CUDA and offload in runtime log",
                "observed": evidence,
                "profile_sha256": profile_digest,
                "raw_artifact_sha256": _sha256(runtime_log.read_bytes()),
            })
            payload = {
                "model": "qwen3.8-27b",
                "messages": [{"role": "user", "content": "Reply with exactly SATYRN_CUDA_OK"}],
                "temperature": 0,
                "top_p": 1,
                "max_tokens": 64,
                "seed": 1,
                "chat_template_kwargs": {"enable_thinking": False},
            }
            responses = []
            for _ in range(2):
                status, body = await asyncio.to_thread(
                    _http_request, server.endpoint + "/chat/completions", 120, payload
                )
                if status != 200:
                    raise RuntimeError(f"inference HTTP status {status}")
                responses.append(json.loads(body)["choices"][0]["message"]["content"].strip())
            passed = responses[0] == responses[1] and "SATYRN_CUDA_OK" in responses[0]
            records.append({
                "kind": "cuda-generation",
                "behavior": "deterministic local generation",
                "status": "passed" if passed else "failed",
                "expected": "two identical SATYRN_CUDA_OK responses",
                "observed": "identical marker responses" if passed else "marker mismatch",
                "response_sha256": [_sha256(value.encode()) for value in responses],
                "raw_artifact_sha256": _sha256(runtime_log.read_bytes()),
            })
            if not passed:
                raise RuntimeError("deterministic generation marker mismatch")
            python = host.toolchain_paths["python"][0]
            external = await _probe(
                runner, python, profile_path, root,
                "import socket; socket.create_connection(('1.1.1.1',80),timeout=2)",
            )
            records.append({
                "kind": "cuda-network-denial",
                "behavior": "external network denied during inference",
                "status": "passed" if external != 0 else "failed",
                "expected": "nonzero command exit",
                "observed": f"exit {external}",
                "raw_artifact_sha256": _sha256((root / "probe.stderr").read_bytes()),
            })
            target = Path.home() / f"satyrn-cuda-forbidden-{uuid.uuid4().hex}"
            outside = await _probe(
                runner, python, profile_path, root,
                "from pathlib import Path; Path(__import__('sys').argv[1]).write_text('bad')",
                str(target),
            )
            passed = outside != 0 and not target.exists()
            if target.exists():
                target.unlink()
            records.append({
                "kind": "cuda-outside-write-denial",
                "behavior": "outside host write denied during inference",
                "status": "passed" if passed else "failed",
                "expected": "nonzero exit and no host file",
                "observed": f"exit {outside}, host file absent",
                "raw_artifact_sha256": _sha256((root / "probe.stderr").read_bytes()),
            })
        except Exception as error:
            records.append({
                "kind": "cuda-qualification-error",
                "behavior": "CUDA qualification",
                "status": "failed",
                "expected": "all CUDA behaviors pass",
                "observed": f"{type(error).__name__}: {str(error)[:500]}",
                "raw_artifact_sha256": _sha256(runtime_log.read_bytes()) if runtime_log.exists() else None,
            })
        finally:
            cleanup_error = None
            if server is not None:
                try:
                    await server.close()
                except Exception as error:
                    cleanup_error = str(error)[:500]
            with socket.socket() as probe:
                occupied = probe.connect_ex(("127.0.0.1", port)) == 0
            passed = cleanup_error is None and not occupied
            records.append({
                "kind": "cuda-cleanup",
                "behavior": "inference process exits and loopback port closes",
                "status": "passed" if passed else "failed",
                "expected": "closed port and no cleanup error",
                "observed": cleanup_error or ("port open" if occupied else "port closed"),
                "raw_artifact_sha256": _sha256(runtime_log.read_bytes()) if runtime_log.exists() else None,
            })
    _write(output, "cuda-qwen", host, host_path, records)
    return 0 if all(record["status"] == "passed" for record in records) else 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("fence", "hardware"))
    parser.add_argument("--host-profile", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    host = load_host_profile(args.host_profile)
    if args.mode == "fence":
        raise SystemExit(qualify_fence(host, args.host_profile, args.output))
    raise SystemExit(asyncio.run(qualify_hardware(host, args.host_profile, args.output)))


if __name__ == "__main__":
    main()
