"""Prove the qualification record and the cleanup rules that it reports."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, override
from unittest.mock import AsyncMock, patch

from satyrn_evals.runtime.json import read_json
from satyrn_evals.sandbox.contract import HostProfile
from satyrn_evals.sandbox.evidence import write_qualification
from satyrn_evals.sandbox.hardware import qualify_hardware
from satyrn_evals.sandbox.process import CommandResult
from satyrn_evals.sandbox.profile import PreflightResult, ProfileRequest

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue
    from satyrn_evals.sandbox.process import CommandRequest, ProcessRunner

PROFILE_DIGEST: str = "a" * 64
RUNTIME_LOG: str = "inference.stderr.log"


class StubProvider:
    """Name one provider revision and write profiles without a sandbox."""

    def preflight(self) -> PreflightResult:
        return PreflightResult("1", "0.16.0", ("stub",))

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        destination.write_text(json.dumps({"phase": request.phase}) + "\n")
        return PROFILE_DIGEST

    def create_runner(self) -> ProcessRunner:
        return StubRunner()

    def package_revision(self) -> str:
        return "0.16.0"


class StubRunner:
    """Run nothing, because a stub server answers every probe."""

    async def start(self, request: CommandRequest) -> StubRunner:
        return self

    async def wait(self) -> CommandResult:
        raise AssertionError("A failing qualification must run no probe")

    async def stop(self) -> None:
        return

    async def run(self, request: CommandRequest) -> CommandResult:
        raise AssertionError("A failing qualification must run no probe")


class StubServer:
    """Stand in for the local inference server that a qualification starts."""

    def __init__(self, *, close_error: RuntimeError | None = None) -> None:
        self.close_error = close_error
        self.offload_evidence = "CUDA offload by stub"
        self.closed = 0

    async def close(self) -> None:
        self.closed += 1
        if self.close_error is not None:
            raise self.close_error


def _host(root: Path) -> tuple[HostProfile, Path]:
    """Return one host profile and the file that the record hashes."""
    python = root / "python"
    python.write_text("#!/bin/sh\nexit 0\n")
    python.chmod(0o755)
    host_path = root / "host.json"
    host_path.write_text("{}\n")
    host = HostProfile(
        providers={},
        inference_executable=root / "llama-server",
        inference_package_revision="b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
        model_path=root / "model.gguf",
        model_sha256="b" * 64,
        toolchain_paths={"python": (python,)},
        source_path=host_path,
    )
    return host, host_path


def _read(path: Path) -> dict[str, JsonValue]:
    document = read_json(path)
    assert isinstance(document, dict)
    return document


def _records(document: dict[str, JsonValue]) -> list[dict[str, JsonValue]]:
    raw = document["records"]
    assert isinstance(raw, list)
    records: list[dict[str, JsonValue]] = []
    for item in raw:
        assert isinstance(item, dict)
        records.append(item)
    return records


class QualificationRecordTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.host, self.host_path = _host(self.base)
        self.output = self.base / "records" / "cuda.json"

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_a_pass_needs_every_record_and_a_failed_or_empty_set_fails(
        self,
    ) -> None:
        """One failed record, or no record at all, must fail the whole run."""
        cases: tuple[tuple[list[JsonValue], str], ...] = (
            ([{"status": "passed"}, {"status": "passed"}], "passed"),
            ([{"status": "passed"}, {"status": "failed"}], "failed"),
            ([{"status": "passed"}, "not an object"], "failed"),
            ([], "failed"),
        )
        for records, expected in cases:
            with self.subTest(records=records):
                write_qualification(
                    self.output,
                    "cuda-qwen",
                    "nono",
                    StubProvider(),
                    self.host,
                    self.host_path,
                    list(records),
                )

                self.assertEqual(_read(self.output)["overall_status"], expected)

    def test_the_record_names_the_provider_revisions_and_the_host_profile(
        self,
    ) -> None:
        """The record must carry the identity that a reader verifies."""
        write_qualification(
            self.output,
            "cuda-qwen",
            "nono",
            StubProvider(),
            self.host,
            self.host_path,
            [{"status": "passed"}],
            {"agent_profile_sha256": PROFILE_DIGEST},
        )

        document = _read(self.output)

        self.assertEqual(document["schema_version"], 2)
        self.assertEqual(document["kind"], "cuda-qwen")
        self.assertEqual(document["package_revision"], "0.16.0")
        self.assertEqual(
            document["inference_package_revision"],
            self.host.inference_package_revision,
        )
        self.assertEqual(
            document["host_profile_sha256"],
            hashlib.sha256(self.host_path.read_bytes()).hexdigest(),
        )
        self.assertEqual(document["profiles"], {"agent_profile_sha256": PROFILE_DIGEST})

    def test_a_record_without_profiles_names_no_digest(self) -> None:
        write_qualification(
            self.output,
            "cuda-qwen",
            "nono",
            StubProvider(),
            self.host,
            self.host_path,
            [{"status": "passed"}],
        )

        self.assertEqual(_read(self.output)["profiles"], {})


class QualificationCleanupTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    async def test_a_clean_cleanup_is_recorded_as_passed(self) -> None:
        """A closed port with no close fault is the passing cleanup record."""
        records, code, server = await self._qualify(close_error=None)

        cleanup = records[-1]
        self.assertEqual(cleanup["kind"], "nono-hardware-cleanup")
        self.assertEqual(cleanup["status"], "passed")
        self.assertEqual(cleanup["observed"], "port closed")
        self.assertEqual(server.closed, 1)
        self.assertEqual(code, 1)

    async def test_a_close_fault_fails_the_cleanup_record(self) -> None:
        """A server that does not stop must fail the cleanup record."""
        failure = RuntimeError("inference process still running")
        records, code, server = await self._qualify(close_error=failure)

        cleanup = records[-1]
        self.assertEqual(cleanup["kind"], "nono-hardware-cleanup")
        self.assertEqual(cleanup["status"], "failed")
        self.assertEqual(cleanup["observed"], str(failure))
        self.assertEqual(server.closed, 1)
        self.assertEqual(code, 1)

    async def test_a_fault_is_one_record_and_the_cleanup_still_runs(self) -> None:
        """The qualification reports its fault and still records the cleanup."""
        records, code, _server = await self._qualify(close_error=None)

        self.assertEqual(
            [record["status"] for record in records],
            ["failed", "failed", "passed"],
        )
        self.assertEqual(records[1]["kind"], "nono-hardware-error")
        self.assertIn("offload", str(records[1]["observed"]))
        self.assertEqual(records[-1]["kind"], "nono-hardware-cleanup")
        self.assertEqual(code, 1)

    async def _qualify(
        self, *, close_error: RuntimeError | None
    ) -> tuple[list[dict[str, JsonValue]], int, StubServer]:
        """Qualify one host that reports no accelerator, without a model."""
        root = self.base / "qualification"
        root.mkdir()
        host, host_path = _host(root)
        output = root / "cuda.json"
        server = StubServer(close_error=close_error)

        def start_server(
            host_profile: HostProfile,
            runner: StubRunner,
            profile: Path,
            trial_root: Path,
            port: int,
            *,
            ready_timeout_seconds: float = 600.0,
        ) -> StubServer:
            """Write the runtime log where the real server writes it."""
            (trial_root / RUNTIME_LOG).write_text("stub runtime log\n")
            return server

        with (
            patch(
                "satyrn_evals.sandbox.hardware.create_provider",
                return_value=StubProvider(),
            ),
            patch(
                "satyrn_evals.sandbox.hardware.LocalQwenServer.start",
                new=AsyncMock(side_effect=start_server),
            ),
            patch(
                "satyrn_evals.sandbox.hardware._hardware_evidence",
                return_value=(False, "no qualified accelerator"),
            ),
        ):
            code = await qualify_hardware("nono", host, host_path, output)

        return _records(_read(output)), code, server


if __name__ == "__main__":
    unittest.main()
