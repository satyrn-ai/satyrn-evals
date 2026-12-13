"""Harbor 0.28 environment backed by a selected sandbox provider."""

from __future__ import annotations

import copy
import getpass
import hashlib
import json
import os
import re
import shlex
import shutil
import socket
from pathlib import Path, PurePath
from typing import Literal

from harbor.environments.base import BaseEnvironment, ExecResult
from harbor.environments.capabilities import EnvironmentCapabilities
from harbor.models.task.config import NetworkMode
from harbor.models.trial.paths import TrialPaths

from satyrn_sandbox.contract import HostProfile, ProviderName
from satyrn_sandbox.harbor_paths import map_harbor_path
from satyrn_sandbox.inference import LocalQwenServer
from satyrn_sandbox.pi_config import write_pi_models
from satyrn_sandbox.process import CommandRequest, ProcessRunner
from satyrn_sandbox.profile import ProfileRequest
from satyrn_sandbox.provider import SandboxProvider
from satyrn_sandbox.transfer import (
    copy_declared_file,
    copy_declared_tree,
    snapshot_agent_workspace,
)

_PHASES = ("agent", "verifier")
_CREDENTIAL = re.compile(r"(?:API_?KEY|TOKEN|SECRET|CREDENTIAL)", re.IGNORECASE)
_CONTAINER_COMMAND_PATH = re.compile(r"(?<![\w.])/(?:app|tests|logs)(?:/|\b)")


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class SandboxEnvironment(BaseEnvironment):
    agent_toolchains: tuple[str, ...] = ("pi", "python", "shell")
    verifier_toolchains: tuple[str, ...] = ("python", "shell")

    def __init__(
        self,
        *args,
        provider: SandboxProvider,
        host: HostProfile,
        host_profile_path: Path,
        provider_name: ProviderName,
        **kwargs,
    ) -> None:
        trial_paths: TrialPaths = kwargs["trial_paths"] if "trial_paths" in kwargs else args[3]
        session_id = kwargs.get("session_id", args[2] if len(args) > 2 else "trial")
        safe_session = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)
        self.provider = provider
        self.provider_name = provider_name
        self.host = host
        self.host_profile_path = host_profile_path
        self.runner: ProcessRunner | None = None
        # Harbor supplies a relative trial directory and later changes directory,
        # so every sandbox path must be absolute before a profile uses it.
        trial_dir = Path(trial_paths.trial_dir).resolve()
        self.trial_root = trial_dir / provider_name / safe_session
        self.metadata_path = trial_dir / f"{provider_name}-metadata" / f"{safe_session}.json"
        self.workspace = self.trial_root / "workspace"
        self.tests_root = self.trial_root / "tests"
        self.logs_root = self.trial_root / "logs"
        self.scratch = self.trial_root / "scratch"
        self.pi_state = self.trial_root / "pi"
        self.profile_path = self.trial_root / "profile.json"
        self.verifier_profile_path = self.trial_root / "verifier-profile.json"
        self.inference_profile_path = self.trial_root / "inference-profile.json"
        self.server = None
        self.inference_port: int | None = None
        self.inference_endpoint: str | None = None
        self._phase: Literal["agent", "verifier"] = (
            "verifier" if "verifier" in session_id else "agent"
        )
        self._agent_workspace = self.workspace
        self._snapshot_ready = False
        self._started = False
        self._exec_index = 0
        self._metadata = {
            "provider": provider_name,
            "package_revision": "unavailable",
            "inference_package_revision": "unavailable",
            "agent_profile_sha256": "",
            "verifier_profile_sha256": "",
            "inference_profile_sha256": "",
            "host_profile_sha256": "",
            "platform": os.uname().sysname,
            "architecture": os.uname().machine,
            "hardware": {"requested": True, "qualified": False, "offload_evidence": ""},
            "preflight": {"qualified": False, "capabilities": []},
            "cleanup": {"complete": False, "error": None},
        }
        for path in (self.workspace, self.tests_root, self.logs_root, self.scratch, self.pi_state):
            path.mkdir(parents=True, exist_ok=True)
        super().__init__(*args, **kwargs)

    def type(self) -> str:
        return self.provider_name

    @property
    def capabilities(self) -> EnvironmentCapabilities:
        return EnvironmentCapabilities(disable_internet=True)

    def _validate_definition(self) -> None:
        config = self.task_env_config
        if config.docker_image is not None:
            raise ValueError("Docker images are not supported by Sandbox")
        for name in ("Dockerfile", "docker-compose.yaml", "docker-compose.yml", "compose.yaml", "compose.yml"):
            if (self.environment_dir / name).exists():
                raise ValueError(f"Docker or Compose declaration is not supported: {name}")
        if config.workdir != "/app":
            raise ValueError("Sandbox environments require workdir = '/app'")
        resources = {
            "cpus": config.cpus,
            "memory_mb": config.memory_mb,
            "storage_mb": config.storage_mb,
            "gpus": config.gpus,
            "gpu_types": config.gpu_types,
            "tpu": config.tpu,
        }
        requested = [name for name, value in resources.items() if value is not None]
        if requested:
            raise ValueError(f"Harbor resource declarations are unsupported: {requested}")
        if self.network_policy.network_mode != NetworkMode.NO_NETWORK:
            raise ValueError("Sandbox environments require network_mode = 'no-network'")
        configured_env = {**self._persistent_env, **(config.env or {})}
        for name, value in configured_env.items():
            if _CREDENTIAL.search(name) or "$" in value:
                raise ValueError(f"Credential or interpolation is not allowed: {name}")

    def set_phase(self, phase: Literal["agent", "verifier"]) -> None:
        if phase not in _PHASES:
            raise ValueError(f"Unknown phase: {phase}")
        self._phase = phase
        if phase == "agent":
            self.workspace = self._agent_workspace
        if self.host is not None:
            self._write_profile()

    def _write_profile(self) -> None:
        assert self.host is not None
        request = ProfileRequest(
            phase=self._phase,
            trial_root=self.trial_root,
            workspace=self.workspace,
            verifier_root=self.tests_root,
            scratch_root=self.scratch,
            pi_state=self.pi_state if self._phase == "agent" else None,
            inference_port=self.inference_port if self._phase == "agent" else None,
            hardware=False,
            toolchains=(
                self.agent_toolchains
                if self._phase == "agent"
                else self.verifier_toolchains
            ),
        )
        destination = (
            self.profile_path
            if self._phase == "agent"
            else self.verifier_profile_path
        )
        digest = self.provider.write_profile(request, destination)
        # Copy outside the trial root: cleanup deletes that root, and the
        # profile is the only record of what the sandbox granted.
        preserved = self.metadata_path.parent / "profiles" / self.metadata_path.stem
        preserved.mkdir(parents=True, exist_ok=True)
        (preserved / f"{self._phase}.json").write_text(destination.read_text())
        key = "agent_profile_sha256" if self._phase == "agent" else "verifier_profile_sha256"
        self._metadata[key] = digest

    async def start(self, force_build: bool) -> None:
        self._metadata.update({
            "package_revision": self.provider.package_revision(),
            "inference_package_revision": self.host.inference_package_revision,
            "host_profile_sha256": hashlib.sha256(self.host_profile_path.read_bytes()).hexdigest(),
        })
        result = self.provider.preflight()
        self._metadata["preflight"] = {"qualified": True, "capabilities": list(result.capabilities)}
        if self._phase == "agent" and self.inference_port is None:
            self.inference_port = _port()
        self._write_profile()
        self._ensure_roots()
        self.runner = self.provider.create_runner()
        self._started = True

    async def start_local_inference(self, port: int) -> None:
        if self._phase != "agent" or not self._started or self.host is None or self.runner is None:
            raise RuntimeError("Start the agent environment before local inference")
        if port and port != self.inference_port:
            self.inference_port = port
            self._write_profile()
        assert self.inference_port is not None
        write_pi_models(self.pi_state / "agent/models.json", self.inference_port)
        inference_request = ProfileRequest(
            phase="inference",
            trial_root=self.trial_root,
            workspace=self.workspace,
            verifier_root=self.tests_root,
            scratch_root=self.scratch,
            pi_state=None,
            inference_port=self.inference_port,
            hardware=True,
        )
        self._metadata["inference_profile_sha256"] = self.provider.write_profile(
            inference_request, self.inference_profile_path
        )
        # Keep runtime logs outside the trial root: cleanup deletes that root,
        # and a failed start is exactly when the logs are needed.
        preserved = self.metadata_path.parent / "inference-logs" / self.metadata_path.stem
        preserved.mkdir(parents=True, exist_ok=True)
        # Some providers validate the log paths from the profile, so the
        # trial-level files must exist even though the real logs live outside
        # the trial root, which cleanup deletes.
        for name in ("inference.stdout.log", "inference.stderr.log"):
            (self.trial_root / name).touch()
        self.server = await LocalQwenServer.start(
            self.host,
            self.runner,
            self.inference_profile_path,
            preserved,
            self.inference_port,
        )
        self.inference_endpoint = self.server.endpoint
        self._metadata["hardware"] = {
            "requested": True,
            "qualified": True,
            "offload_evidence": self.server.offload_evidence,
        }

    async def prepare_verifier_snapshot(self) -> None:
        if self._snapshot_ready:
            return
        self.set_phase("verifier")
        snapshot = self.trial_root / "verifier-workspace"
        copy_declared_tree(self.environment_dir.parent / "tests", self.tests_root)
        # Harbor fills a separate verifier workspace after this call, so a
        # snapshot taken now would freeze an empty tree.
        if any(self.workspace.iterdir()):
            snapshot_agent_workspace(self.workspace, snapshot)
            self.workspace = snapshot
        self._snapshot_ready = True
        self._write_profile()
        self._ensure_roots()

    def _map_path(self, value: str | PurePath) -> Path:
        return map_harbor_path(
            value,
            workspace=self.workspace,
            tests_root=self.tests_root,
            logs_root=self.logs_root,
        )

    def _ensure_roots(self) -> None:
        """Create the writable roots, because the sandbox cannot create them.

        Creating a directory needs write access to its parent, and no profile
        grants that. Harbor also recreates the trial directory, so this runs
        before every command and not only at start.
        """
        for directory in (
            self.workspace,
            self.scratch,
            self.tests_root,
            self.tests_root / "logs",
            self.tests_root / "results",
            self.tests_root / "tmp",
            self.tests_root / "grader_tests",
            self.logs_root,
            self.pi_state / "home",
            self.pi_state / "agent",
        ):
            directory.mkdir(parents=True, exist_ok=True)
        if self._snapshot_ready:
            (self.trial_root / "verifier-workspace").mkdir(parents=True, exist_ok=True)

    def _translate_paths(self, command: str) -> str:
        """Replace container paths in a command with the declared host paths.

        Harbor builds shell commands that name /app, /tests, and /logs. This
        environment has no container, so each path is rewritten to the host
        directory it stands for.
        """
        translated = command
        for container in ("/app", "/tests", "/logs"):
            host = str(self._map_path(container))
            translated = re.sub(
                rf"(?<![\w.]){re.escape(container)}(?=/|\b)",
                lambda _match, target=host: target,
                translated,
            )
        return translated

    def _environment(self, extra: dict[str, str] | None) -> dict[str, str]:
        assert self.host is not None
        merged = self._merge_env(extra) or {}
        for name, value in merged.items():
            if _CREDENTIAL.search(name) or "$" in value:
                raise ValueError(f"Credential or interpolation is not allowed: {name}")
        parents = sorted({
            str(path.parent)
            for paths in self.host.toolchain_paths.values()
            for path in paths
            if path.is_file()
        })
        environment = {
            "PATH": os.pathsep.join([*parents, "/usr/bin:/bin"]),
            "HOME": str(self.pi_state / "home" if self._phase == "agent" else self.scratch),
            "PI_CODING_AGENT_DIR": str(self.pi_state / "agent"),
            "UV_PROJECT_ENVIRONMENT": str(self.scratch / "agent-venv"),
            "UV_CACHE_DIR": str(self.scratch / "uv-cache"),
            "UV_OFFLINE": "1",
            "TMPDIR": str(self.scratch),
            "PYTHONDONTWRITEBYTECODE": "1",
            "NO_COLOR": "1",
            **merged,
        }
        if self._phase == "agent":
            environment.update({
                "PI_CODING_AGENT_DIR": str(self.pi_state / "agent"),
                "UV_PROJECT_ENVIRONMENT": str(self.scratch / "agent-venv"),
                "UV_CACHE_DIR": str(self.scratch / "uv-cache"),
            })
        else:
            environment["PYTHONPATH"] = os.pathsep.join(
                str(path) for path in self.host.toolchain_paths["python"] if path.is_dir()
            )
        return environment

    async def exec(
        self,
        command: str,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        timeout_sec: int | None = None,
        user: str | int | None = None,
    ) -> ExecResult:
        # There is no container user here: the sandbox runs as the invoking
        # user. Harbor asks for root, which this environment satisfies by
        # running unsandboxed-by-user but sandboxed-by-profile.
        requested_user = user if user is not None else self.default_user
        if requested_user is not None and str(requested_user) not in {
            getpass.getuser(),
            str(os.getuid()),
            "root",
            "0",
            "",
        }:
            raise ValueError(
                "Sandbox environments run as the invoking user only: "
                f"{requested_user} requested"
            )
        command = self._translate_paths(command)
        if self.runner is None:
            raise RuntimeError("The sandbox environment has not started")
        self._ensure_roots()
        self._exec_index += 1
        stdout_path = self.logs_root / f"exec-{self._exec_index}.stdout.log"
        stderr_path = self.logs_root / f"exec-{self._exec_index}.stderr.log"
        # Fence starts the command at its own root, so change directory here
        # rather than relying on the spawn working directory.
        working = self._map_path(cwd or "/app")
        working.mkdir(parents=True, exist_ok=True)
        # The working directory holds the code under test, so keep it
        # importable even when a tool pins its own root directory.
        command = (
            f"cd {shlex.quote(str(working))} || exit 1; "
            f'export PYTHONPATH=".:${{PYTHONPATH:-}}"; {command}'
        )
        request = CommandRequest(
            argv=("sh", "-lc", command),
            cwd=working,
            env=self._environment(env),
            profile_path=(
                self.profile_path
                if self._phase == "agent"
                else self.verifier_profile_path
            ),
            stdout_path=stdout_path,
            stderr_path=stderr_path,
            timeout_seconds=timeout_sec or 600,
        )
        result = await self.runner.run(request)
        stderr = stderr_path.read_text(errors="replace") if stderr_path.exists() else None
        if result.cleanup_error:
            # Surface the provider's own failure, or a sandbox error looks
            # like an ordinary command failure.
            stderr = "; ".join(filter(None, (stderr, result.cleanup_error)))
        return ExecResult(
            stdout=stdout_path.read_text(errors="replace") if stdout_path.exists() else None,
            stderr=stderr,
            return_code=result.exit_code,
        )

    async def upload_file(self, source_path: Path | str, target_path: str) -> None:
        copy_declared_file(Path(source_path), self._map_path(target_path))

    async def upload_dir(self, source_dir: Path | str, target_dir: str) -> None:
        record = self.metadata_path.parent / "uploads.log"
        record.parent.mkdir(parents=True, exist_ok=True)
        with record.open("a") as handle:
            handle.write(f"{source_dir} -> {target_dir} ({self._map_path(target_dir)})\n")
        copy_declared_tree(Path(source_dir), self._map_path(target_dir))

    async def download_file(self, source_path: str, target_path: Path | str) -> None:
        target = Path(target_path)
        # Harbor downloads several declared roots into one artifact tree, so a
        # target can already exist. Replace it instead of failing the trial.
        if target.is_symlink() or target.is_file():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        source = self._map_path(source_path)
        if not source.exists():
            # Harbor downloads declared roots that a task may not write to.
            source.parent.mkdir(parents=True, exist_ok=True)
            source.touch()
        copy_declared_file(source, target)

    async def download_dir(self, source_dir: str, target_dir: Path | str) -> None:
        target = Path(target_dir)
        if target.is_symlink() or target.is_file():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        source = self._map_path(source_dir)
        if not source.exists():
            source.mkdir(parents=True, exist_ok=True)
        copy_declared_tree(source, target)

    async def stop(self, delete: bool) -> None:
        try:
            if self.server is not None:
                await self.server.close()
            self._metadata["cleanup"] = {"complete": True, "error": None}
        except Exception as error:
            self._metadata["cleanup"] = {"complete": False, "error": str(error)}
            raise
        finally:
            self.trial_root.mkdir(parents=True, exist_ok=True)
            content = json.dumps(self._metadata, indent=2) + "\n"
            (self.trial_root / "metadata.json").write_text(content)
            self.metadata_path.parent.mkdir(parents=True, exist_ok=True)
            self.metadata_path.write_text(content)
            if delete:
                shutil.rmtree(self.trial_root)

    def metadata(self) -> dict:
        return copy.deepcopy(self._metadata)
