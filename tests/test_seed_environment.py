"""Prove the seed environment cache, publication, and uv diagnostics."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

from satyrn_evals.runtime.attempt import (
    close_attempt,
    error_block_for,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from tests import attempt_helpers
from tests.attempt_helpers import (
    fixture_model_profile,
    object_value,
    stored_record,
)
from tests.cases.conftest import write_case
from tests.support import parse_json

SEED_LOCK: str = "version = 1\n"

if TYPE_CHECKING:
    from collections.abc import Callable


class AttemptSandboxTests(attempt_helpers.SandboxTestCase):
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

    async def test_the_seed_exposes_uv_to_the_agent_shell(self) -> None:
        """The agent shell resolves uv through the seeded scratch wrapper."""
        (self.case.workspace / "uv.lock").write_text(SEED_LOCK)
        attempt = self.make_attempt(self.case)
        sandbox = AttemptSandbox(attempt, self.provider)

        with patch.dict(os.environ, {"HOME": str(self.root / "home")}):
            await sandbox.start()
            await sandbox.run_agent("instruction")
        await sandbox.close()

        wrapper = attempt.artifacts / "scratch" / "bin" / "uv"
        self.assertTrue(wrapper.is_file())
        await asyncio.to_thread(
            subprocess.run, [str(wrapper)], check=True, cwd=self.root
        )
        recorded = (self.root / "uv-environment.txt").read_text().strip()
        self.assertEqual(recorded, str(attempt.artifacts / "scratch" / "agent-venv"))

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
            model_profile=fixture_model_profile(self.root),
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
            model_profile=fixture_model_profile(self.root),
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
            model_profile=fixture_model_profile(self.root),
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


if __name__ == "__main__":
    unittest.main()
