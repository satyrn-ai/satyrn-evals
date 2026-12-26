"""Prove the qualification record and the cleanup rules that it reports."""

from __future__ import annotations

import hashlib
import json
import platform
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, override
from unittest.mock import AsyncMock, patch

from satyrn_evals.runtime.json import read_json
from satyrn_evals.sandbox.contract import HostProfile
from satyrn_evals.sandbox.evidence import write_qualification
from satyrn_evals.sandbox.hardware import qualify_hardware
from satyrn_evals.sandbox.model_profile import ModelProfile, ModelSettings
from satyrn_evals.sandbox.process import CommandResult
from satyrn_evals.sandbox.profile import PreflightResult, ProfileRequest
from tests.model_profile_helpers import model_settings
from tests.support import as_object, field, parse_json

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue
    from satyrn_evals.sandbox.process import CommandRequest, ProcessRunner

PROFILE_DIGEST: str = "a" * 64
RUNTIME_LOG: str = "inference.stderr.log"


class StubProvider:
    """Name one provider revision and write profiles without a sandbox."""

    def __init__(self) -> None:
        self.runner = StubRunner()

    def preflight(self) -> PreflightResult:
        return PreflightResult("1", "0.16.0", ("stub",))

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        destination.write_text(json.dumps({"phase": request.phase}) + "\n")
        return PROFILE_DIGEST

    def create_runner(self) -> ProcessRunner:
        return self.runner

    def package_revision(self) -> str:
        return "0.16.0"


class StubRunner:
    """Answer each qualification probe from the output file that it names."""

    def __init__(self) -> None:
        self.requests: list[CommandRequest] = []

    async def start(self, request: CommandRequest) -> StubRunner:
        return self

    def exited(self) -> bool:
        return False

    async def wait(self) -> CommandResult:
        raise AssertionError("A stub runner starts no command")

    async def stop(self) -> None:
        return

    async def run(self, request: CommandRequest) -> CommandResult:
        self.requests.append(request)
        stdout = request.stdout_path
        stderr = request.stderr_path
        assert stdout is not None
        assert stderr is not None
        if stdout.name.startswith("generation-"):
            stdout.write_text("SATYRN_CUDA_OK\n")
            return _command_result(0)
        stderr.write_text("denied\n")
        return _command_result(1)


def _command_result(exit_code: int) -> CommandResult:
    return CommandResult(
        exit_code=exit_code,
        started_at="start",
        finished_at="stop",
        cleanup_error=None,
    )


class StubServer:
    """Stand in for the local inference server that a qualification starts."""

    def __init__(self, *, close_error: RuntimeError | None = None) -> None:
        self.close_error = close_error
        self.endpoint = "http://127.0.0.1:9931/v1"
        self.offload_evidence = "CUDA offload; Metal offload; stub"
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
        toolchain_paths={"python": (python,)},
        source_path=host_path,
    )
    return host, host_path


def _model_profile(root: Path, settings: ModelSettings | None = None) -> ModelProfile:
    """Return one model profile over the fixture weights of a test root."""
    weights = root / "model.gguf"
    weights.write_bytes(b"model")
    return ModelProfile(
        settings=model_settings() if settings is None else settings,
        path=weights,
        source_path=root / "model-profile.json",
        profile_sha256="e" * 64,
    )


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
                    "cuda",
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
            "cuda",
            "nono",
            StubProvider(),
            self.host,
            self.host_path,
            [{"status": "passed"}],
            {"agent_profile_sha256": PROFILE_DIGEST},
        )

        document = _read(self.output)

        self.assertEqual(document["schema_version"], 2)
        self.assertEqual(document["kind"], "cuda")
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
            "cuda",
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
        document, code, server = await self._qualify(close_error=None)

        cleanup = _records(document)[-1]
        self.assertEqual(cleanup["kind"], "nono-hardware-cleanup")
        self.assertEqual(cleanup["status"], "passed")
        self.assertEqual(cleanup["observed"], "port closed")
        self.assertEqual(server.closed, 1)
        self.assertEqual(document["overall_status"], "failed")
        self.assertEqual(code, 1)

    async def test_a_close_fault_fails_the_cleanup_record(self) -> None:
        """A server that does not stop must fail the cleanup record."""
        failure = RuntimeError("inference process still running")
        document, code, server = await self._qualify(close_error=failure)

        cleanup = _records(document)[-1]
        self.assertEqual(cleanup["kind"], "nono-hardware-cleanup")
        self.assertEqual(cleanup["status"], "failed")
        self.assertEqual(cleanup["observed"], str(failure))
        self.assertEqual(server.closed, 1)
        self.assertEqual(document["overall_status"], "failed")
        self.assertEqual(code, 1)

    async def test_a_fault_is_one_record_and_the_cleanup_still_runs(self) -> None:
        """The qualification reports its fault and still records the cleanup."""
        document, code, _server = await self._qualify(close_error=None)
        records = _records(document)

        self.assertEqual(
            [record["status"] for record in records],
            ["failed", "failed", "passed"],
        )
        self.assertEqual(records[1]["kind"], "nono-hardware-error")
        self.assertIn("offload", str(records[1]["observed"]))
        self.assertEqual(records[-1]["kind"], "nono-hardware-cleanup")
        self.assertEqual(document["overall_status"], "failed")
        self.assertEqual(code, 1)

    async def test_a_passing_qualification_reports_zero_and_passed(self) -> None:
        """The process result and the written status come from one rule.

        The two outputs describe the same qualification, so they must agree
        for a passing record set as well as for a failing one.
        """
        document, code, _server = await self._qualify(close_error=None, qualified=True)

        records = _records(document)
        self.assertTrue(records)
        self.assertEqual(
            [record["status"] for record in records],
            ["passed"] * len(records),
        )
        self.assertEqual(document["overall_status"], "passed")
        self.assertEqual(code, 0)

    async def test_the_generic_qualification_kind_names_no_model(self) -> None:
        """The record kind names the accelerator only, not a specific model."""
        for system, expected in (("Linux", "cuda"), ("Darwin", "metal")):
            with self.subTest(system=system):
                document, code, _server = await self._qualify(
                    close_error=None,
                    qualified=True,
                    root_suffix=system,
                    system=system,
                )

                self.assertEqual(document["overall_status"], "passed")
                self.assertEqual(code, 0)
                self.assertEqual(document["kind"], expected)

    async def test_the_marker_payload_comes_from_the_pinned_model(self) -> None:
        """The qualification probe must ask for the pinned model and sampling.

        The hardware evidence names the model that the probe served, so a
        settings change must reach the probe payload.
        """
        settings = replace(
            model_settings(),
            id="pinned-model",
            seed=7,
            temperature=0.5,
            top_p=0.25,
        )
        document, code, _server = await self._qualify(
            close_error=None, qualified=True, settings=settings
        )

        payloads = [
            as_object(parse_json(request.argv[-1]))
            for request in self.provider.runner.requests
            if request.stdout_path.name.startswith("generation-")
        ]
        self.assertEqual(document["overall_status"], "passed")
        self.assertEqual(code, 0)
        self.assertEqual(len(payloads), 2)
        for payload in payloads:
            self.assertEqual(field(payload, "model"), "pinned-model")
            self.assertEqual(field(payload, "seed"), 7)
            self.assertEqual(field(payload, "temperature"), 0.5)
            self.assertEqual(field(payload, "top_p"), 0.25)

    async def test_a_host_without_a_runnable_python_names_the_toolchain(self) -> None:
        """A toolchain with no executable must report a clear fault.

        The qualification runs its probes through the python toolchain. A
        profile that names no runnable entry must say so, instead of failing
        with the obscured error that a bare `next()` raises.
        """
        unavailable = self.base / "python-not-runnable"
        unavailable.write_text("not executable")

        document, code, _server = await self._qualify(
            close_error=None, qualified=True, python_paths=(unavailable,)
        )

        error_record = _records(document)[1]
        observed = str(error_record["observed"])
        self.assertEqual(document["overall_status"], "failed")
        self.assertEqual(code, 1)
        self.assertIn("python", observed)
        self.assertNotIn("StopIteration", observed)

    async def test_failing_records_report_one_in_both_outputs(self) -> None:
        """Every failing record set must report the same status and exit code."""
        for close_error in (None, RuntimeError("inference process still running")):
            with self.subTest(close_error=close_error):
                document, code, _server = await self._qualify(
                    close_error=close_error, root_suffix=str(close_error)
                )

                self.assertEqual(document["overall_status"], "failed")
                self.assertEqual(code, 1)

    async def _qualify(
        self,
        *,
        close_error: RuntimeError | None,
        qualified: bool = False,
        root_suffix: str = "",
        python_paths: tuple[Path, ...] | None = None,
        settings: ModelSettings | None = None,
        system: str | None = None,
    ) -> tuple[dict[str, JsonValue], int, StubServer]:
        """Qualify one host with stubs, and without a model or a network."""
        root = self.base / f"qualification-{qualified}-{root_suffix}"
        root.mkdir()
        host, host_path = _host(root)
        if python_paths is not None:
            host.toolchain_paths["python"] = python_paths
        output = root / "cuda.json"
        server = StubServer(close_error=close_error)
        provider = StubProvider()
        self.provider = provider

        def start_server(
            host_profile: HostProfile,
            model: ModelProfile,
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

        evidence = (
            (True, "stub accelerator")
            if qualified
            else (False, "no qualified accelerator")
        )
        with (
            patch(
                "satyrn_evals.sandbox.hardware.create_provider",
                return_value=provider,
            ),
            patch(
                "satyrn_evals.sandbox.hardware.LocalModelServer.start",
                new=AsyncMock(side_effect=start_server),
            ),
            patch(
                "satyrn_evals.sandbox.hardware._hardware_evidence",
                return_value=evidence,
            ),
            patch(
                "satyrn_evals.sandbox.hardware.socket.create_connection",
            ),
            patch(
                "satyrn_evals.sandbox.hardware.platform.system",
                return_value=platform.system() if system is None else system,
            ),
        ):
            code = await qualify_hardware(
                "nono",
                host,
                host_path,
                output,
                _model_profile(root, settings),
            )

        return _read(output), code, server


if __name__ == "__main__":
    unittest.main()
