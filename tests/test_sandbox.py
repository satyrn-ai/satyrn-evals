"""Prove sandbox preflight, stage separation, and profile rules."""

from __future__ import annotations

import json
import os
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Literal, cast, override

from satyrn_evals.runtime.attempt import (
    close_attempt,
    error_block_for,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.runtime.verifier import PROBE_RESULT_ENV
from satyrn_evals.sandbox.agent import SUBSTITUTE_AGENT
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from tests import attempt_helpers
from tests.attempt_helpers import (
    DOCTYPE_CHECK,
    case_with_network,
    case_with_toolchains,
    fixture_model_profile,
    object_value,
    stored_record,
)


class ProbeRunner(attempt_helpers.FakeRunner):
    """Add probe responses and result observations to the trial runner."""

    def __init__(self) -> None:
        super().__init__()
        self.probe_exit_code = 0
        self.probe_error_stage: Literal["proxy", "sandbox", "worker"] | None = None
        self.probe_cleanup_error: str | None = None
        self.results: list[CommandResult] = []
        self.verifier_probe_results: list[dict[str, object] | None] = []

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        if request.profile_path.name == "sandbox-probe.json":
            self.requests.append(request)
            self.events.append("probe")
            probe_result = Path(request.env[PROBE_RESULT_ENV])
            if self.probe_exit_code == 0:
                probe_result.write_text(json.dumps({"fresh": True}))
            result = CommandResult(
                self.probe_exit_code,
                "start",
                "stop",
                self.probe_cleanup_error,
                error_stage=self.probe_error_stage,
            )
            self.results.append(result)
            return result
        result = await super().run(request)
        self.results.append(result)
        if "pytest" in request.argv and PROBE_RESULT_ENV in request.env:
            probe_result = Path(request.env[PROBE_RESULT_ENV])
            self.verifier_probe_results.append(
                json.loads(probe_result.read_text()) if probe_result.exists() else None
            )
        return result


def _case_with_probe(case: attempt_helpers.LoadedCase) -> attempt_helpers.LoadedCase:
    interface = case.spec.interface.model_copy(update={"probe": "application_probe.py"})
    return replace(case, spec=case.spec.model_copy(update={"interface": interface}))


class AttemptSandboxTests(attempt_helpers.SandboxTestCase):
    async def test_the_selected_model_starts_the_sandbox(self) -> None:
        """The selected model profile is the one that the trial serves."""
        sandbox = AttemptSandbox(self.attempt, self.provider)

        await sandbox.start()

        self.assertIsNotNone(sandbox.host)
        await sandbox.close()

    async def test_agent_verifier_and_inference_use_separate_profiles(self) -> None:
        await self.sandbox.start()
        await self.sandbox.run_agent("instruction")
        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertIs(self.sandbox.provider, self.provider)
        agent = self.runner.requests[0]
        application = self.runner.requests[1]
        verifier = self.runner.requests[2]
        self.assertNotEqual(agent.profile_path, verifier.profile_path)
        self.assertNotEqual(application.profile_path, verifier.profile_path)
        self.assertNotEqual(agent.profile_path, self.sandbox.inference_profile_path)
        self.assertNotEqual(
            application.profile_path, self.sandbox.inference_profile_path
        )
        self.assertEqual(
            json.loads(agent.profile_path.read_text()),
            {"phase": "agent", "hardware": False},
        )
        self.assertEqual(
            json.loads(application.profile_path.read_text()),
            {"phase": "application", "hardware": False},
        )
        self.assertEqual(
            json.loads(verifier.profile_path.read_text()),
            {"phase": "verifier", "hardware": False},
        )
        self.assertEqual(
            json.loads(self.sandbox.inference_profile_path.read_text()),
            {"phase": "inference", "hardware": True},
        )
        await_call = self.inference_start.await_args
        assert await_call is not None
        inference_args = cast("tuple[object, object, object, object]", await_call.args)
        self.assertEqual(inference_args[3], self.sandbox.inference_profile_path)
        metadata = self.sandbox.metadata()
        self.assertEqual(metadata.provider, "nono")
        self.assertEqual(metadata.package_revision, "selected+commit")
        self.assertEqual(len(metadata.inference_profile_sha256), 64)
        for request in (agent, application, verifier):
            self.assertNotIn("OPENROUTER_API_KEY", request.env)
            self.assertFalse(any("docker" in argument for argument in request.argv))
        await self.sandbox.close()
        self.assertEqual(self.server.closed, 1)
        self.assertTrue(self.sandbox.metadata().cleanup.complete)

    async def test_an_inference_revision_mismatch_fails_preflight(self) -> None:
        profile = json.loads(self.host_path.read_text())
        profile["inference_package_revision"] = "b9190+wrong"
        self.host_path.write_text(json.dumps(profile))

        with self.assertRaisesRegex(
            AttemptStageError, "inference package revision mismatch"
        ) as caught:
            await self.sandbox.start_verifier()

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertEqual(self.provider.preflight_calls, 0)
        self.assertEqual(self.provider.profile_writes, [])

    async def test_a_substitute_agent_ignores_an_inference_revision_mismatch(
        self,
    ) -> None:
        profile = json.loads(self.host_path.read_text())
        profile["inference_package_revision"] = "b9190+wrong"
        self.host_path.write_text(json.dumps(profile))
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=self.host_path,
            run_root=self.root / "substitute-revision-run",
            model_profile=fixture_model_profile(self.root),
        )
        attempt = prepare_attempt(
            "pydantic-evals", config, self.case, agent=SUBSTITUTE_AGENT
        )
        sandbox = AttemptSandbox(attempt, self.provider)

        await sandbox.start_verifier()

        self.assertEqual(self.provider.preflight_calls, 1)

    async def test_the_selected_provider_serves_the_sandbox(self) -> None:
        attempt = self.make_attempt(self.case)
        sandbox = AttemptSandbox(attempt, self.provider)

        await sandbox.start_verifier()

        self.assertIs(sandbox.provider, self.provider)
        self.assertEqual(sandbox.metadata().provider, "nono")

    async def test_grader_starts_the_application_before_the_verifier_and_stops_it(
        self,
    ) -> None:
        await self.sandbox.start()

        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertEqual(self.runner.events, ["application", "verifier", "stop"])
        self.assertEqual(
            self.runner.requests[0].profile_path,
            self.sandbox.application_profile_path,
        )
        self.assertEqual(
            self.runner.requests[1].profile_path,
            self.sandbox.verifier_profile_path,
        )
        self.assertFalse((self.attempt.artifacts / "sandbox-probe.json").exists())
        await self.sandbox.close()

    def _probe_sandbox(self) -> tuple[AttemptSandbox, ProbeRunner]:
        (self.case.grader / "application_probe.py").write_text("print('probe')\n")
        attempt = self.make_attempt(_case_with_probe(self.case))
        sandbox = AttemptSandbox(attempt, self.provider)
        runner = ProbeRunner()
        self.provider.runner = runner
        return sandbox, runner

    async def test_a_probe_case_writes_its_profile_and_runs_probe_first(self) -> None:
        sandbox, runner = self._probe_sandbox()
        await sandbox.start_verifier()

        await sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertEqual(runner.events, ["probe", "application", "verifier", "stop"])
        self.assertEqual(runner.verifier_probe_results, [{"fresh": True}])
        self.assertTrue((sandbox.attempt.artifacts / "sandbox-probe.json").is_file())
        self.assertEqual(
            [request.profile_path.name for request in runner.requests],
            ["sandbox-probe.json", "sandbox-application.json", "sandbox-verifier.json"],
        )
        probe_profile = next(
            request
            for request in self.provider.profile_writes
            if request.probe_script is not None
        )
        self.assertEqual(probe_profile.phase, "application")
        self.assertEqual(
            probe_profile.probe_script,
            sandbox.verifier_root / "probe" / "application_probe.py",
        )
        self.assertEqual(
            probe_profile.scratch_root,
            sandbox.verifier_root / "probe-results",
        )

    async def test_a_probe_sandbox_fault_is_a_verifier_fault(self) -> None:
        sandbox, runner = self._probe_sandbox()
        runner.probe_error_stage = "sandbox"
        runner.probe_cleanup_error = "sandbox: the profile was rejected"
        await sandbox.start_verifier()

        with self.assertRaises(AttemptStageError) as caught:
            await sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertEqual(caught.exception.stage, "verifier")
        self.assertIn("application sandbox", str(caught.exception))
        self.assertEqual(runner.events, ["probe"])

    async def test_an_application_sandbox_fault_is_a_verifier_fault(self) -> None:
        """A fault of the application sandbox is not a failed check.

        The provider records the fault on the command, and `stop()` does not
        raise it. The trial must read it from the application result, or the
        checks would report a failed check for a broken sandbox.
        """
        await self.sandbox.start_verifier()
        self.runner.application_error_stage = "sandbox"
        self.runner.application_cleanup_error = "sandbox: the profile was rejected"

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertEqual(caught.exception.stage, "verifier")
        self.assertIn("application sandbox", str(caught.exception))
        self.assertIn("sandbox: the profile was rejected", str(caught.exception))

    async def test_an_application_cleanup_fault_is_a_cleanup_fault(self) -> None:
        await self.sandbox.start_verifier()
        self.runner.application_cleanup_error = "kill: operation not permitted"

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertEqual(caught.exception.stage, "cleanup")
        self.assertIn("application cleanup", str(caught.exception))

    async def test_start_verifier_starts_neither_agent_nor_inference(self) -> None:
        await self.sandbox.start_verifier()

        self.inference_start.assert_not_awaited()
        self.assertEqual(self.runner.requests, [])
        self.assertFalse(self.sandbox.metadata().hardware.requested)
        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)
        request = self.runner.requests[-1]
        self.assertIn("pytest", request.argv)
        self.assertIn(
            "/run/current-system/sw/bin",
            request.env["PATH"].split(os.pathsep),
        )
        self.assertTrue(
            (self.sandbox.verifier_root / "grader_tests" / "layout.json").is_file()
        )

    async def test_substitute_agent_skips_inference_and_uses_its_toolchain(
        self,
    ) -> None:
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=self.host_path,
            run_root=self.root / "substitute-run",
            model_profile=fixture_model_profile(self.root),
        )
        attempt = prepare_attempt(
            "pydantic-evals", config, self.case, agent=SUBSTITUTE_AGENT
        )
        sandbox = AttemptSandbox(attempt, self.provider)

        await sandbox.start()
        self.inference_start.assert_not_awaited()
        self.assertFalse(sandbox.metadata().hardware.requested)
        await sandbox.run_agent("instruction")
        request = self.runner.requests[0]
        self.assertEqual(request.argv[0], str(self.root / "python"))
        self.assertNotIn("satyrn-local/qwen3.8-27b", request.argv)
        await sandbox.close()

    async def test_a_substitute_agent_does_not_probe_the_pi_version(self) -> None:
        """The Pi version check applies to a Pi agent, not to every agent."""
        # The stub reports another version, so an unconditional Pi probe fails.
        host_path = self._write_host(pi_version="1.6.1")
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_path,
            run_root=self.root / "substitute-run-version",
            model_profile=fixture_model_profile(self.root),
        )
        attempt = prepare_attempt(
            "pydantic-evals", config, self.case, agent=SUBSTITUTE_AGENT
        )
        sandbox = AttemptSandbox(attempt, self.provider)

        await sandbox.start()
        await sandbox.run_agent("instruction")

        self.assertEqual(self.runner.requests[-1].argv[0], str(self.root / "python"))
        await sandbox.close()

    async def test_a_pi_binary_with_no_version_report_is_a_preflight_fault(
        self,
    ) -> None:
        """An unreadable version must not pass the check silently."""
        host_path = self._write_host(pi_version="")
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_path,
            run_root=self.root / "silent-pi-run",
            model_profile=fixture_model_profile(self.root),
        )
        attempt = prepare_attempt("pydantic-evals", config, self.case)
        sandbox = AttemptSandbox(attempt, self.provider)

        with self.assertRaises(AttemptStageError) as caught:
            await sandbox.start_verifier()

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertIn("no semantic version", str(caught.exception))
        self.inference_start.assert_not_awaited()
        self.assertEqual(self.runner.requests, [])

    async def test_a_pi_pre_release_version_is_a_preflight_fault(self) -> None:
        """`1.10.0-beta` names a pre-release, not the frozen release."""
        await self._refuse_pi_version("1.10.0-beta")

    async def test_a_pi_four_part_version_is_a_preflight_fault(self) -> None:
        """`1.10.0.1` is not one semantic version, so it cannot match."""
        await self._refuse_pi_version("1.10.0.1")

    async def test_a_pi_version_with_an_extra_token_is_a_preflight_fault(
        self,
    ) -> None:
        """A report with extra text must not match on its prefix."""
        await self._refuse_pi_version("1.10.0 extra")

    async def test_a_pi_version_split_across_streams_is_a_preflight_fault(
        self,
    ) -> None:
        """Require one stdout report.

        The two streams must not combine into the frozen version. The stub
        prints `1.10` with no line end on stdout and `.0` on stderr, so the old
        probe read the concatenation `1.10.0`.
        """
        host_path = self._write_host()
        pi = self.root / "pi"
        pi.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "--version" ]; then\n'
            '  printf "1.10"\n'
            '  printf ".0" >&2\n'
            "  exit 0\n"
            "fi\n"
            "exit 0\n"
        )
        pi.chmod(0o755)
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_path,
            run_root=self.root / "split-stream-run",
            model_profile=fixture_model_profile(self.root),
        )
        attempt = prepare_attempt("pydantic-evals", config, self.case)
        sandbox = AttemptSandbox(attempt, self.provider)

        with self.assertRaises(AttemptStageError) as caught:
            await sandbox.start_verifier()

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertIn("stderr", str(caught.exception))
        self.assertIn(".0", str(caught.exception))
        self.inference_start.assert_not_awaited()
        self.assertEqual(self.runner.requests, [])

    async def _refuse_pi_version(self, reported: str) -> None:
        """Prove preflight refuses one version report and starts nothing."""
        host_path = self._write_host(pi_version=reported)
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_path,
            run_root=self.root / f"version-run-{reported.replace(' ', '-')}",
            model_profile=fixture_model_profile(self.root),
        )
        attempt = prepare_attempt("pydantic-evals", config, self.case)
        sandbox = AttemptSandbox(attempt, self.provider)

        with self.assertRaises(AttemptStageError) as caught:
            await sandbox.start_verifier()

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertIn(reported, str(caught.exception))
        self.assertIn("no semantic version", str(caught.exception))
        self.inference_start.assert_not_awaited()
        self.assertEqual(self.runner.requests, [])

    async def test_preflight_failure_prevents_agent_startup(self) -> None:
        self.provider.preflight_error = "missing namespace"

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.start()

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertEqual(self.provider.preflight_roots, [self.attempt.artifacts])
        self.assertEqual(self.runner.requests, [])
        self.inference_start.assert_not_awaited()

    async def test_proxy_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.proxy_error = True

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_agent("instruction")

        self.assertEqual(caught.exception.stage, "proxy")
        await self.sandbox.close()

    async def test_proxy_failure_without_a_message_keeps_its_stage(self) -> None:
        await self.sandbox.start()
        self.runner.proxy_empty_error = True

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_agent("instruction")

        self.assertEqual(caught.exception.stage, "proxy")
        self.assertEqual(str(caught.exception), "proxy fault without a message")
        await self.sandbox.close()

    async def test_sandbox_failure_without_a_message_keeps_exit_125(self) -> None:
        await self.sandbox.start()
        self.runner.sandbox_empty_error = True

        result = await self.sandbox.run_agent("instruction")

        self.assertEqual(result.exit_code, 125)
        self.assertEqual(result.error_stage, "sandbox")
        self.assertIsNone(result.cleanup_error)
        await self.sandbox.close()

    async def test_proxy_text_in_cleanup_does_not_route_a_fault(self) -> None:
        await self.sandbox.start()
        self.runner.agent_cleanup_error = "proxy: diagnostic text only"

        result = await self.sandbox.run_agent("instruction")

        self.assertEqual(result.exit_code, 0)
        self.assertIsNone(result.error_stage)
        await self.sandbox.close()

    async def test_hardware_failure_is_distinct(self) -> None:
        self.inference_start.side_effect = RuntimeError("missing CUDA")

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.start()

        self.assertEqual(caught.exception.stage, "hardware")
        self.assertFalse(self.sandbox.metadata().hardware.qualified)

    async def test_agent_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.fail_phase = "agent"

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_agent("instruction")

        self.assertEqual(caught.exception.stage, "agent")
        await self.sandbox.close()

    async def test_verifier_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.fail_phase = "verifier"

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertEqual(caught.exception.stage, "verifier")
        self.assertEqual(self.runner.events, ["application", "verifier", "stop"])
        await self.sandbox.close()

    async def test_cleanup_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.server.close_error = RuntimeError("still running")

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.close()

        self.assertEqual(caught.exception.stage, "cleanup")
        self.assertFalse(self.sandbox.metadata().cleanup.complete)

    async def test_a_case_that_needs_a_missing_toolchain_stops_at_preflight(
        self,
    ) -> None:
        case = case_with_toolchains(
            self.temporary_case, ("pi", "python", "llama.cpp", "node")
        )
        attempt = self.make_attempt(case)
        AttemptSandbox(attempt, self.provider)

        with self.assertRaises(AttemptStageError) as caught:
            await run_agent_async(attempt, self.provider)

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertIn("node", str(caught.exception))
        self.assertEqual(self.runner.requests, [])
        self.assertEqual(self.provider.preflight_calls, 0)
        attempt.error = error_block_for(caught.exception)
        await close_attempt(attempt)
        record = write_public_record(attempt)
        self.assertEqual(record.status, "sandbox_failed")
        self.assertEqual(record.error, attempt.error)
        stored = stored_record(attempt)
        self.assertEqual(object_value(stored["error"])["stage"], "preflight")

    async def test_a_case_with_open_network_stops_at_preflight(self) -> None:
        case = case_with_network(self.temporary_case, "open")
        attempt = self.make_attempt(case)
        AttemptSandbox(attempt, self.provider)

        with self.assertRaises(AttemptStageError) as caught:
            await run_agent_async(attempt, self.provider)

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertIn("loopback-only", str(caught.exception))
        self.assertEqual(self.runner.requests, [])


if __name__ == "__main__":
    unittest.main()
