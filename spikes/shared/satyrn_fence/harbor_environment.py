"""Harbor 0.28 environment backed by Fence and local host paths."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import socket
from pathlib import Path, PurePath, PurePosixPath
from typing import Literal

from harbor.environments.base import BaseEnvironment, ExecResult
from harbor.environments.capabilities import EnvironmentCapabilities
from harbor.models.task.config import NetworkMode
from harbor.models.trial.paths import TrialPaths

from satyrn_fence.contract import load_host_profile
from satyrn_fence.inference import LocalQwenServer
from satyrn_fence.pi_config import write_pi_models
from satyrn_fence.process import CommandRequest, FenceProcessRunner
from satyrn_fence.profile import ProfileRequest, build_profile, preflight, write_profile
from satyrn_fence.transfer import (
    copy_declared_file,
    copy_declared_tree,
    resolve_declared_path,
    snapshot_agent_workspace,
)

_PHASES = ("agent", "verifier")
_CREDENTIAL = re.compile(r"(?:API_?KEY|TOKEN|SECRET|CREDENTIAL)", re.IGNORECASE)
_CONTAINER_COMMAND_PATH = re.compile(r"(?<![\w.])/(?:app|tests|logs)(?:/|\b)")


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class FenceEnvironment(BaseEnvironment):
    def __init__(
        self,
        *args,
        host_profile_path: str | Path | None = None,
        **kwargs,
    ) -> None:
        trial_paths: TrialPaths = kwargs["trial_paths"] if "trial_paths" in kwargs else args[3]
        session_id = kwargs.get("session_id", args[2] if len(args) > 2 else "trial")
        safe_session = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)
        self.trial_root = trial_paths.trial_dir / "fence" / safe_session
        self.metadata_path = trial_paths.trial_dir / "fence-metadata" / f"{safe_session}.json"
        self.workspace = self.trial_root / "workspace"
        self.tests_root = self.trial_root / "tests"
        self.logs_root = self.trial_root / "logs"
        self.scratch = self.trial_root / "scratch"
        self.pi_state = self.trial_root / "pi"
        self.profile_path = self.trial_root / "profile.json"
        self.inference_profile_path = self.trial_root / "inference-profile.json"
        self.host_profile_path = Path(host_profile_path) if host_profile_path else (
            Path(__file__).resolve().parents[1] / "host-profile.local.json"
        )
        self.host = None
        self.runner = None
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
            "provider": "fence",
            "fence_package_revision": "unavailable",
            "inference_package_revision": "unavailable",
            "agent_profile_sha256": "",
            "verifier_profile_sha256": "",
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

    @staticmethod
    def type() -> str:
        return "fence"

    @property
    def capabilities(self) -> EnvironmentCapabilities:
        return EnvironmentCapabilities(disable_internet=True)

    def _validate_definition(self) -> None:
        config = self.task_env_config
        if config.docker_image is not None:
            raise ValueError("Docker images are not supported by Fence")
        for name in ("Dockerfile", "docker-compose.yaml", "docker-compose.yml", "compose.yaml", "compose.yml"):
            if (self.environment_dir / name).exists():
                raise ValueError(f"Docker or Compose declaration is not supported: {name}")
        if config.workdir != "/app":
            raise ValueError("Fence requires workdir = '/app'")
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
            raise ValueError("Fence requires network_mode = 'no-network'")
        for name, value in self._persistent_env.items():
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
            verifier_root=self.trial_root,
            scratch_root=self.scratch,
            pi_state=self.pi_state if self._phase == "agent" else None,
            inference_port=self.inference_port if self._phase == "agent" else None,
            hardware=False,
        )
        digest = write_profile(build_profile(request, self.host), self.profile_path)
        key = "agent_profile_sha256" if self._phase == "agent" else "verifier_profile_sha256"
        self._metadata[key] = digest

    async def start(self, force_build: bool) -> None:
        self.host = load_host_profile(self.host_profile_path)
        provider = self.host.provider_config("fence")
        self._metadata.update({
            "fence_package_revision": provider.package_revision,
            "inference_package_revision": self.host.inference_package_revision,
            "host_profile_sha256": hashlib.sha256(self.host_profile_path.read_bytes()).hexdigest(),
        })
        result = preflight(self.host)
        self._metadata["preflight"] = {"qualified": True, "capabilities": list(result.capabilities)}
        if self._phase == "agent" and self.inference_port is None:
            self.inference_port = _port()
        self._write_profile()
        self.runner = FenceProcessRunner(provider.executable)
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
            verifier_root=self.trial_root,
            scratch_root=self.scratch,
            pi_state=None,
            inference_port=self.inference_port,
            hardware=True,
        )
        write_profile(
            build_profile(inference_request, self.host), self.inference_profile_path
        )
        self.server = await LocalQwenServer.start(
            self.host,
            self.runner,
            self.inference_profile_path,
            self.trial_root,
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
        snapshot_agent_workspace(self.workspace, snapshot)
        copy_declared_tree(self.environment_dir.parent / "tests", self.tests_root)
        self.workspace = snapshot
        self._snapshot_ready = True
        self._write_profile()

    def _map_path(self, value: str | PurePath) -> Path:
        path = PurePosixPath(str(value))
        if path.is_absolute():
            for root, target in (
                (PurePosixPath("/app"), self.workspace),
                (PurePosixPath("/tests"), self.tests_root),
                (PurePosixPath("/logs"), self.logs_root),
            ):
                if path == root:
                    return target
                if root in path.parents:
                    return resolve_declared_path(target, PurePath(*path.relative_to(root).parts))
            raise ValueError(f"Path is outside declared roots: {value}")
        return resolve_declared_path(self.workspace, PurePath(*path.parts))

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
        if user is not None or self.default_user is not None:
            raise ValueError("Fence does not support user overrides")
        if _CONTAINER_COMMAND_PATH.search(command):
            raise ValueError("Use path parameters instead of container paths in commands")
        if self.runner is None:
            raise RuntimeError("The Fence environment has not started")
        self._exec_index += 1
        stdout_path = self.logs_root / f"exec-{self._exec_index}.stdout.log"
        stderr_path = self.logs_root / f"exec-{self._exec_index}.stderr.log"
        request = CommandRequest(
            argv=("bash", "-lc", command),
            cwd=self._map_path(cwd or "/app"),
            env=self._environment(env),
            profile_path=self.profile_path,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
            timeout_seconds=timeout_sec or 600,
        )
        result = await self.runner.run(request)
        return ExecResult(
            stdout=stdout_path.read_text(errors="replace") if stdout_path.exists() else None,
            stderr=stderr_path.read_text(errors="replace") if stderr_path.exists() else None,
            return_code=result.exit_code,
        )

    async def upload_file(self, source_path: Path | str, target_path: str) -> None:
        copy_declared_file(Path(source_path), self._map_path(target_path))

    async def upload_dir(self, source_dir: Path | str, target_dir: str) -> None:
        copy_declared_tree(Path(source_dir), self._map_path(target_dir))

    async def download_file(self, source_path: str, target_path: Path | str) -> None:
        target = Path(target_path)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        copy_declared_file(self._map_path(source_path), target)

    async def download_dir(self, source_dir: str, target_dir: Path | str) -> None:
        copy_declared_tree(self._map_path(source_dir), Path(target_dir))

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
