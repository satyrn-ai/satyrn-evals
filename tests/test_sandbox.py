"""Prove the sandbox stages, profiles, preflight, and grader timeout."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast, override
from unittest.mock import AsyncMock, patch

from satyrn_evals.cases.fixture import prove_fixture
from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.attempt import (
    Attempt,
    close_attempt,
    error_block_for,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.grade import GRADER_TIMEOUT_SECONDS
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.runtime.verifier import VERIFIER_WORKSPACE_NAME, VerifierPaths
from satyrn_evals.runtime.verifier import verifier_paths as real_verifier_paths
from satyrn_evals.sandbox.agent import PI_AGENT, SUBSTITUTE_AGENT
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.pinned import model_pin
from satyrn_evals.sandbox.process import CommandRequest
from tests.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    case_with_model,
    case_with_network,
    case_with_toolchains,
    object_value,
    stored_record,
)
from tests.cases.conftest import TemporaryCase, write_case
from tests.support import parse_json

DOCTYPE_CHECK: str = "grader_tests/test_home.py::test_home_has_html5_doctype"
SEED_LOCK: str = "version = 1\n"

if TYPE_CHECKING:
    from collections.abc import Callable
APP_CHECK: str = "grader_tests/test_app.py::test_app_is_importable"
HOSTILE_MARKER: str = "hostile-pytest-ran"
HOSTILE_PYTEST: str = f"""\
from pathlib import Path

Path({HOSTILE_MARKER!r}).write_text("ran")
raise SystemExit(66)
"""
APP_GRADER: str = """\
import os
import sys

import pytest  # noqa: F401 - the trusted module is imported before the workspace

workspace = os.environ["SATYRN_VERIFIER_WORKSPACE"]
sys.path.insert(0, workspace)

from app import app  # noqa: E402 - the trusted variable names the workspace


def test_app_is_importable() -> None:
    assert app == "trusted app"
"""


def _verifier_owner(request: CommandRequest) -> Path:
    """Return the directory that one verifier request treats as its root.

    The proof and the trial each own a root. Both name the verifier tree and
    the copied workspace below it, so the shape of the two requests is the
    same and the roots are not.
    """
    return request.cwd.parent.parent


def _verifier_shape(root: Path) -> tuple[list[str], dict[str, str]]:
    """Return every path below one verifier root and its trusted file contents.

    The proof overlays a baseline on the copied workspace, so the workspace
    contents differ by design and are compared by path only. The layout and
    every trusted file outside the workspace must be the same.
    """
    paths: list[str] = []
    trusted: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        paths.append(str(relative))
        if relative.parts[0] != VERIFIER_WORKSPACE_NAME and path.is_file():
            trusted[str(relative)] = path.read_text(encoding="utf-8", errors="replace")
    return paths, trusted


def _without_root(environment: dict[str, str], root: Path) -> dict[str, str]:
    """Return one environment with the caller's own root replaced by a name."""
    return {
        key: value.replace(str(root), "{root}") for key, value in environment.items()
    }


class AttemptSandboxTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.host_path = self._write_host()
        self.temporary_case = write_case(self.root / "repo")
        self.case = self._load(self.temporary_case)
        self.runner = FakeRunner()
        self.provider = FakeProvider(self.runner)
        self.server = FakeServer()
        self.inference_start = patch(
            "satyrn_evals.runtime.sandbox.LocalQwenServer.start",
            new=AsyncMock(return_value=self.server),
        ).start()
        # The fixture model is not the pinned weights, so the contract reads a
        # pin that names the fixture digest for the length of the test.
        patch(
            "satyrn_evals.sandbox.contract.model_pin",
            return_value=replace(
                model_pin(), sha256=hashlib.sha256(b"model").hexdigest()
            ),
        ).start()
        self.attempt = self.make_attempt(self.case)
        self.sandbox = AttemptSandbox(self.attempt, self.provider)

    @override
    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    def _write_host(
        self,
        *,
        with_uv: bool = True,
        pi_version: str = PI_AGENT.version,
        uv_failure: str | None = None,
    ) -> Path:
        executables: dict[str, Path] = {}
        for name in ("pi", "python", "llama-server", "sh"):
            executable = self.root / name
            if name == "pi":
                executable.write_text(
                    "#!/bin/sh\n"
                    f'if [ "$1" = "--version" ]; then printf "%s\\n" '
                    f'"{pi_version}"; exit 0; fi\n'
                    "exit 0\n"
                )
            else:
                executable.write_text("#!/bin/sh\nexit 0\n")
            executable.chmod(0o755)
            executables[name] = executable
        recorded_environment = self.root / "uv-environment.txt"
        recorded_arguments = self.root / "uv-arguments.txt"
        uv = self.root / "uv"
        if with_uv:
            if uv_failure is None:
                uv.write_text(
                    "#!/bin/sh\n"
                    f"printf '%s\\n' \"$UV_PROJECT_ENVIRONMENT\" > '{recorded_environment}'\n"
                    f"printf '%s\\n' \"$@\" > '{recorded_arguments}'\n"
                    "mkdir -p .venv\n"
                )
            else:
                # The stub fails and prints one diagnostic line on stderr.
                uv.write_text(f'#!/bin/sh\nprintf "%s\\n" "{uv_failure}" >&2\nexit 1\n')
            uv.chmod(0o755)
        else:
            # The declaration names a uv path, and the path is not a file.
            uv = self.root / "absent" / "uv"
        executables["uv"] = uv
        model = self.root / "model.gguf"
        model.write_bytes(b"model")
        host_path = self.root / "host.json"
        host_path.write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "providers": {"nono": {"package_revision": "0.16.0"}},
                    "inference_executable": str(executables["llama-server"]),
                    "inference_package_revision": (
                        "b9190+b64739ea393b3c9d07cc9907e0a611f707838051"
                    ),
                    "model_path": str(model),
                    "model_sha256": hashlib.sha256(b"model").hexdigest(),
                    "toolchain_paths": {
                        "pi": [str(executables["pi"])],
                        "python": [
                            str(executables["python"]),
                            str(executables["uv"]),
                        ],
                        "llama.cpp": [str(executables["llama-server"])],
                        "shell": [str(executables["sh"])],
                    },
                }
            )
        )
        return host_path

    def _load(self, temporary_case: TemporaryCase) -> LoadedCase:
        registry = Registry.load(temporary_case.root)
        return load_case(registry.entry(temporary_case.entry.id), temporary_case.root)

    def make_attempt(self, case: LoadedCase) -> Attempt:
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=self.host_path,
            run_root=self.root / "run",
        )
        return prepare_attempt("pydantic-evals", config, case)

    async def test_a_case_model_that_is_not_the_pinned_one_is_a_preflight_fault(
        self,
    ) -> None:
        """A bare or foreign model id must fail before inference.

        Pi is asked to run the provider-prefixed pinned model, so a case that
        names another string would make every trial an agent fault.
        """
        case = case_with_model(self.temporary_case, "qwen3.8-27b")
        attempt = self.make_attempt(case)

        with self.assertRaises(AttemptStageError) as caught:
            await AttemptSandbox(attempt, self.provider).start()

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertIn("satyrn-local/qwen3.8-27b", str(caught.exception))
        self.assertIn("qwen3.8-27b", str(caught.exception))

    async def test_a_case_model_from_another_provider_is_a_preflight_fault(
        self,
    ) -> None:
        """Another provider prefix names a model that this host does not serve."""
        case = case_with_model(self.temporary_case, "openrouter/qwen3.8-27b")
        attempt = self.make_attempt(case)

        with self.assertRaises(AttemptStageError) as caught:
            await AttemptSandbox(attempt, self.provider).start()

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertIn("openrouter/qwen3.8-27b", str(caught.exception))

    async def test_the_pinned_pi_model_starts_the_sandbox(self) -> None:
        """The pinned provider-prefixed id is the one that the case must name."""
        sandbox = AttemptSandbox(self.attempt, self.provider)

        await sandbox.start()

        self.assertIsNotNone(sandbox.host)

    async def test_agent_verifier_and_inference_use_separate_profiles(self) -> None:
        await self.sandbox.start()
        await self.sandbox.run_agent("instruction")
        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertIs(self.sandbox.provider, self.provider)
        agent, verifier = self.runner.requests[0], self.runner.requests[1]
        self.assertNotEqual(agent.profile_path, verifier.profile_path)
        self.assertNotEqual(agent.profile_path, self.sandbox.inference_profile_path)
        self.assertEqual(
            json.loads(agent.profile_path.read_text()),
            {"phase": "agent", "hardware": False},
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
        inference_args = cast("tuple[object, object, object]", await_call.args)
        self.assertEqual(inference_args[2], self.sandbox.inference_profile_path)
        metadata = self.sandbox.metadata()
        self.assertEqual(metadata.provider, "nono")
        self.assertEqual(metadata.package_revision, "selected+commit")
        self.assertEqual(len(metadata.inference_profile_sha256), 64)
        for request in (agent, verifier):
            self.assertNotIn("OPENROUTER_API_KEY", request.env)
            self.assertFalse(any("docker" in argument for argument in request.argv))
        await self.sandbox.close()
        self.assertEqual(self.server.closed, 1)
        self.assertTrue(self.sandbox.metadata().cleanup.complete)

    async def test_uv_sync_isolates_the_project_environment(self) -> None:
        (self.case.workspace / "uv.lock").write_text("version = 1\n")
        attempt = self.make_attempt(self.case)
        sandbox = AttemptSandbox(attempt, self.provider)

        with patch.dict(
            os.environ,
            {
                "HOME": str(self.root),
                "UV_PROJECT_ENVIRONMENT": str(self.root / "outer-venv"),
            },
        ):
            await sandbox.start()
            await sandbox.run_agent("instruction")
        await sandbox.close()

        recorded = (self.root / "uv-environment.txt").read_text().strip()
        self.assertEqual(
            recorded,
            str(attempt.artifacts / "scratch" / "venv-build" / ".venv"),
        )

    async def test_two_cases_do_not_share_one_seed_environment(self) -> None:
        """The seed cache is per case, not per lock file.

        Two approved cases can name the same lock file and the same
        interpreter. A shared entry would give the second case the first
        case's installed project, so each case gets its own entry.
        """
        (self.case.workspace / "uv.lock").write_text(SEED_LOCK)
        other = self._load(write_case(self.root / "other-repo", case_id="beta"))
        (other.workspace / "uv.lock").write_text(SEED_LOCK)
        self.assertNotEqual(self.case.sha256, other.sha256)

        with patch.dict(os.environ, {"HOME": str(self.root / "home")}):
            await run_agent_async(self.make_attempt(self.case), self.provider)
            await run_agent_async(self.make_attempt(other), self.provider)

        self.assertEqual(len(self._seed_entries()), 2)

    async def test_a_repeated_attempt_reuses_the_seed_environment(self) -> None:
        """A repeated attempt of one case reuses its environment offline.

        The second attempt must not run the seed step again, so a host tool
        that no longer works cannot disturb it.
        """
        (self.case.workspace / "uv.lock").write_text(SEED_LOCK)

        with patch.dict(os.environ, {"HOME": str(self.root / "home")}):
            await run_agent_async(self.make_attempt(self.case), self.provider)
            uv = self.root / "uv"
            uv.write_text("#!/bin/sh\nexit 1\n")
            uv.chmod(0o755)
            await run_agent_async(self.make_attempt(self.case), self.provider)

        self.assertEqual(len(self._seed_entries()), 1)

    async def test_the_seed_uses_the_first_runnable_interpreter(self) -> None:
        """A first entry that cannot run must not build the seed environment.

        A host profile can name a directory or a file without the execute
        bit. The shared rule skips it, so the seed step builds with the
        executable below it instead of handing uv an unusable path.
        """
        (self.case.workspace / "uv.lock").write_text(SEED_LOCK)
        unavailable = self.root / "python-not-runnable"
        unavailable.write_text("not executable")
        profile = object_value(parse_json(self.host_path.read_text()))
        toolchains = object_value(profile["toolchain_paths"])
        python_paths = toolchains["python"]
        assert isinstance(python_paths, list)
        toolchains["python"] = [str(unavailable), *python_paths]
        self.host_path.write_text(json.dumps(profile))

        with patch.dict(os.environ, {"HOME": str(self.root / "home")}):
            await run_agent_async(self.make_attempt(self.case), self.provider)

        arguments = (self.root / "uv-arguments.txt").read_text().splitlines()
        interpreter = arguments[arguments.index("--python") + 1]
        self.assertNotEqual(interpreter, str(unavailable))
        self.assertEqual(Path(interpreter).name, "python")

    def _seed_entries(self) -> list[Path]:
        """Return the seed environment cache entries below the test home."""
        cache = self._seed_root()
        return sorted(cache.iterdir()) if cache.is_dir() else []

    def _seed_root(self) -> Path:
        return self.root / "home" / ".cache" / "satyrn-evals" / "venvs"

    async def test_a_failed_publication_leaves_no_cache_entry(self) -> None:
        """A copy that fails must not leave an entry that a trial trusts.

        An interrupted seed leaves a partial directory. A later trial that
        finds it would copy a broken environment, and the agent's tests would
        fail for infrastructure reasons. The failed copy must leave nothing.
        """
        (self.case.workspace / "uv.lock").write_text(SEED_LOCK)
        seed_root = self._seed_root()
        forward = cast("Callable[..., str]", shutil.copytree)

        def fail_publication(
            source: Path, destination: Path, *args: object, **kwargs: object
        ) -> str:
            if seed_root in Path(destination).parents:
                Path(destination).mkdir(parents=True, exist_ok=True)
                (Path(destination) / "partial.txt").write_text("partial")
                raise OSError("no space left on device")
            return forward(source, destination, *args, **kwargs)

        with (
            patch.dict(os.environ, {"HOME": str(self.root / "home")}),
            patch(
                "satyrn_evals.runtime.sandbox.shutil.copytree",
                side_effect=fail_publication,
            ),
            self.assertRaises(AttemptStageError),
        ):
            await run_agent_async(self.make_attempt(self.case), self.provider)

        self.assertEqual(self._seed_entries(), [])

    async def test_a_published_entry_is_not_overwritten_by_a_late_copy(
        self,
    ) -> None:
        """A concurrent publisher keeps the entry that it published.

        Two trials can build the same entry at once. The slower copy must not
        replace the complete entry with its own, and it must not fail the
        trial that made it.
        """
        (self.case.workspace / "uv.lock").write_text(SEED_LOCK)
        seed_root = self._seed_root()
        forward = cast("Callable[..., str]", shutil.copytree)

        def publish_meanwhile(
            source: Path, destination: Path, *args: object, **kwargs: object
        ) -> str:
            target = Path(destination)
            if seed_root in target.parents:
                published = target.parent / target.name.partition(".tmp-")[0]
                published.mkdir(parents=True, exist_ok=True)
                (published / "concurrent.txt").write_text("complete")
            return forward(source, destination, *args, **kwargs)

        with (
            patch.dict(os.environ, {"HOME": str(self.root / "home")}),
            patch(
                "satyrn_evals.runtime.sandbox.shutil.copytree",
                side_effect=publish_meanwhile,
            ),
        ):
            await run_agent_async(self.make_attempt(self.case), self.provider)

        entries = self._seed_entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(
            [path.name for path in sorted(entries[0].iterdir())], ["concurrent.txt"]
        )

    async def test_a_failed_uv_seed_reports_the_uv_diagnostic(self) -> None:
        """A failed seed step must carry what uv printed, not only the exit code.

        The seed step builds the agent environment on the host. When uv fails,
        the public error must hold uv's own message, and the existing agent
        stage and the command context must stay.
        """
        diagnostic = "No solution found for the frozen lock file"
        host_path = self._write_host(uv_failure=diagnostic)
        (self.case.workspace / "uv.lock").write_text("version = 1\n")
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_path,
            run_root=self.root / "failed-seed-run",
        )
        attempt = prepare_attempt("pydantic-evals", config, self.case)

        with (
            patch.dict(os.environ, {"HOME": str(self.root)}),
            self.assertRaises(AttemptStageError) as caught,
        ):
            await run_agent_async(attempt, self.provider)

        message = str(caught.exception)
        self.assertEqual(caught.exception.stage, "agent")
        self.assertIn(diagnostic, message)
        self.assertIn("uv", message)
        self.assertIn("returned non-zero exit status 1", message)
        self.assertEqual(self.runner.requests, [])
        attempt.error = error_block_for(caught.exception)
        await close_attempt(attempt)
        record = write_public_record(attempt)
        self.assertEqual(record.status, "agent_failed")
        stored_error = object_value(stored_record(attempt)["error"])
        self.assertEqual(stored_error["stage"], "agent")
        self.assertIn(diagnostic, str(stored_error["message"]))

    async def test_a_stdout_only_uv_diagnostic_reaches_the_public_error(
        self,
    ) -> None:
        """A tool that reports on stdout still supplies the cause.

        The seed helper reads stderr first. This stub writes the cause on
        stdout only, so the fallback must carry it into the public error.
        """
        error = await self._seed_failure(
            'printf "%s\\n" "no wheel for the frozen lock"\nexit 1\n',
            "stdout-seed-run",
        )

        message = str(error)
        self.assertEqual(error.stage, "agent")
        self.assertIn("no wheel for the frozen lock", message)
        self.assertIn("returned non-zero exit status 1", message)

    async def test_a_silent_uv_failure_keeps_the_old_message(self) -> None:
        """An empty capture adds no text, so the old message stays whole."""
        error = await self._seed_failure("exit 1\n", "silent-seed-run")

        message = str(error)
        self.assertEqual(error.stage, "agent")
        self.assertIn(str(self.root / "uv"), message)
        self.assertIn("returned non-zero exit status 1", message)
        self.assertTrue(message.endswith("exit status 1."))

    async def _seed_failure(self, uv_script: str, run_name: str) -> AttemptStageError:
        """Run the seed step with one uv stub and return the public fault."""
        host_path = self._write_host()
        uv = self.root / "uv"
        uv.write_text("#!/bin/sh\n" + uv_script)
        uv.chmod(0o755)
        (self.case.workspace / "uv.lock").write_text("version = 1\n")
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_path,
            run_root=self.root / run_name,
        )
        attempt = prepare_attempt("pydantic-evals", config, self.case)

        with (
            patch.dict(os.environ, {"HOME": str(self.root)}),
            self.assertRaises(AttemptStageError) as caught,
        ):
            await run_agent_async(attempt, self.provider)
        return caught.exception

    async def test_a_host_profile_without_a_usable_uv_is_a_preflight_fault(
        self,
    ) -> None:
        """A host profile fault must not be charged to the agent stage.

        The case has a lock file, so the trial needs uv, and this host profile
        names only a uv path that is not a file. The public record must carry
        the preflight stage and an explicit message, not an empty message on
        the agent stage.
        """
        host_path = self._write_host(with_uv=False)
        (self.case.workspace / "uv.lock").write_text("version = 1\n")
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_path,
            run_root=self.root / "no-uv-run",
        )
        attempt = prepare_attempt("pydantic-evals", config, self.case)

        with (
            patch.dict(os.environ, {"HOME": str(self.root)}),
            self.assertRaises(AttemptStageError) as caught,
        ):
            await run_agent_async(attempt, self.provider)

        self.assertEqual(caught.exception.stage, "preflight")
        self.assertEqual(
            str(caught.exception), "The host profile names no uv executable"
        )
        self.assertEqual(self.runner.requests, [])
        attempt.error = error_block_for(caught.exception)
        await close_attempt(attempt)
        record = write_public_record(attempt)
        self.assertEqual(record.status, "sandbox_failed")
        stored_error = object_value(stored_record(attempt)["error"])
        self.assertEqual(stored_error["stage"], "preflight")
        self.assertEqual(
            stored_error["message"], "The host profile names no uv executable"
        )

    async def test_the_selected_provider_serves_the_sandbox(self) -> None:
        attempt = self.make_attempt(self.case)
        sandbox = AttemptSandbox(attempt, self.provider)

        await sandbox.start_verifier()

        self.assertIs(sandbox.provider, self.provider)
        self.assertEqual(sandbox.metadata().provider, "nono")

    async def test_start_verifier_starts_neither_agent_nor_inference(self) -> None:
        await self.sandbox.start_verifier()

        self.inference_start.assert_not_awaited()
        self.assertEqual(self.runner.requests, [])
        self.assertFalse(self.sandbox.metadata().hardware.requested)
        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)
        request = self.runner.requests[0]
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
        self.assertEqual(self.runner.requests, [])
        self.inference_start.assert_not_awaited()

    async def test_proxy_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.proxy_error = True

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_agent("instruction")

        self.assertEqual(caught.exception.stage, "proxy")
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

    async def test_the_grader_uses_the_shared_timeout(self) -> None:
        await self.sandbox.start_verifier()

        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertEqual(
            self.runner.requests[-1].timeout_seconds,
            GRADER_TIMEOUT_SECONDS,
        )

    async def test_a_missing_grader_file_is_a_verifier_fault(self) -> None:
        """The trial refuses an expected check that names no grader file.

        The fixture proof reports such a check as a case fault. The trial
        must refuse the same check at the verifier stage, so one invalid
        node id is not refused by one path and graded by the other.
        """
        await self.sandbox.start_verifier()

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_grader("grader_tests/test_absent.py::test_absent", 1)

        self.assertEqual(caught.exception.stage, "verifier")
        self.assertIn("test_absent.py", str(caught.exception))
        self.assertEqual(self.runner.requests, [])

    def test_the_proof_and_the_trial_build_the_same_verifier_request(
        self,
    ) -> None:
        """The proof and a trial must run the one shared verifier contract.

        Both paths copy the grader and the workspace the same way, so for the
        same case, host, node id, and index they must run the same command in
        the same directory with the same environment and the same time limit.
        Each caller supplies only the log directory and the profile file name
        below the root that it owns.

        The proof runs its own event loop, so this test drives both paths
        from a synchronous method.
        """
        prove_fixture(
            self.provider,
            load_host_profile(self.host_path),
            self.case,
            self.case.known_good,
            hardware=False,
        )
        proof = self.runner.requests[-1]
        asyncio.run(self.sandbox.start_verifier())
        asyncio.run(self.sandbox.run_grader(DOCTYPE_CHECK, 1))
        trial = self.runner.requests[-1]

        proof_root = _verifier_owner(proof)
        trial_root = _verifier_owner(trial)
        self.assertNotEqual(proof_root, trial_root)
        self.assertEqual(
            tuple(
                argument.replace(str(proof_root), "{root}") for argument in proof.argv
            ),
            tuple(
                argument.replace(str(trial_root), "{root}") for argument in trial.argv
            ),
        )
        self.assertEqual(
            _without_root(proof.env, proof_root),
            _without_root(trial.env, trial_root),
        )
        self.assertEqual(proof.timeout_seconds, trial.timeout_seconds)
        self.assertEqual(
            proof.cwd.relative_to(proof_root),
            trial.cwd.relative_to(trial_root),
        )
        self.assertEqual(proof.profile_path.parent, proof_root)
        self.assertEqual(trial.profile_path.parent, trial_root)
        self.assertEqual(proof.stdout_path.name, trial.stdout_path.name)
        self.assertEqual(proof.stderr_path.name, trial.stderr_path.name)
        self.assertEqual(
            proof.stdout_path.relative_to(proof_root),
            Path("verifier") / "logs" / proof.stdout_path.name,
        )
        self.assertEqual(trial.stdout_path.parent, trial_root)

    def test_the_proof_and_the_trial_build_the_same_verifier_tree(self) -> None:
        """Both callers must build one verifier tree, not two look-alikes.

        The factory owns the directories, the snapshot name, and the grader
        copy. A proof that passes on a tree that a trial never builds proves
        nothing, so each caller must produce the same layout and the same
        trusted files below the root that it owns.
        """
        trees: list[tuple[list[str], dict[str, str]]] = []

        def record(
            root: Path,
            grader_source: Path,
            workspace_source: Path,
            profile: Path,
            log_directory: Path,
        ) -> VerifierPaths:
            paths = real_verifier_paths(
                root, grader_source, workspace_source, profile, log_directory
            )
            trees.append(_verifier_shape(root))
            return paths

        with (
            patch("satyrn_evals.cases.fixture.verifier_paths", side_effect=record),
            patch("satyrn_evals.runtime.sandbox.verifier_paths", side_effect=record),
        ):
            prove_fixture(
                self.provider,
                load_host_profile(self.host_path),
                self.case,
                self.case.known_good,
                hardware=False,
            )
            asyncio.run(self.sandbox.start_verifier())
            asyncio.run(self.sandbox.run_grader(DOCTYPE_CHECK, 1))

        self.assertEqual(len(trees), 2)
        self.assertEqual(trees[0], trees[1])
        paths, trusted = trees[0]
        self.assertIn("grader_tests/test_home.py", trusted)
        for name in ("logs", "results", "tmp", VERIFIER_WORKSPACE_NAME):
            self.assertIn(name, paths)

    def run_captured_command(
        self, request: CommandRequest
    ) -> subprocess.CompletedProcess[str]:
        """Run one captured verifier command with the test interpreter."""
        environment = {
            key: value
            for key, value in {**os.environ, **request.env}.items()
            if not key.startswith("PYTEST")
        }
        return subprocess.run(
            [sys.executable, *request.argv[1:]],
            cwd=request.cwd,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    async def test_the_grader_never_reads_a_config_above_the_verifier_root(
        self,
    ) -> None:
        """A config file above the verifier root must not reach the grader.

        pytest climbs from the directory that it runs in to the first config
        file. Here the config above the verifier root carries an addopts
        selector, so a grader that read it selects no check and exits 5. The
        trusted config keeps root discovery inside the verifier root, so the
        expected check runs and exits 0.
        """
        above = self.root / "pyproject.toml"
        above.write_text('[tool.pytest]\nini_options.addopts = "-k no_such_check"\n')
        await self.sandbox.start_verifier()

        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        request = self.runner.requests[-1]
        config = self.sandbox.verifier_root / "pytest.ini"
        self.assertEqual(request.argv[request.argv.index("-c") + 1], str(config))
        self.assertTrue(config.is_file())
        self.assertTrue(config.is_relative_to(self.sandbox.verifier_root))
        completed = self.run_captured_command(request)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    async def test_a_workspace_module_cannot_shadow_trusted_pytest(self) -> None:
        """An agent pytest module must not replace the trusted one.

        The agent workspace holds a pytest module that would end the run with
        its own exit code. The trusted grader imports pytest before it adds
        the workspace to `sys.path` from the trusted variable, so the check
        runs, and the application still imports from the workspace.
        """
        (self.case.grader / "test_app.py").write_text(APP_GRADER)
        (self.attempt.workspace / "app.py").write_text("app = 'trusted app'\n")
        (self.attempt.workspace / "pytest.py").write_text(HOSTILE_PYTEST)
        await self.sandbox.start_verifier()

        await self.sandbox.run_grader(APP_CHECK, 1)

        request = self.runner.requests[-1]
        self.assertIn("-P", request.argv)
        completed = self.run_captured_command(request)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertFalse((self.sandbox.verifier_workspace / HOSTILE_MARKER).exists())


if __name__ == "__main__":
    unittest.main()
