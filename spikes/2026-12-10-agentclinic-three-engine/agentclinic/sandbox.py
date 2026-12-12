"""Own one agent trial, its local inference, and its verifier sandbox."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import platform
import socket
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from satyrn_fence.contract import HostProfile, load_host_profile
from satyrn_fence.inference import LocalQwenServer
from satyrn_fence.pi_config import write_pi_models
from satyrn_fence.process import CommandRequest, FenceProcessRunner
from satyrn_fence.profile import ProfileRequest, build_profile, preflight, write_profile
from satyrn_fence.transfer import (
    copy_declared_tree,
    resolve_declared_path,
    snapshot_agent_workspace,
)

from agentclinic.task import ROOT, SUITE

if TYPE_CHECKING:
    from agentclinic.attempt import Attempt


class AttemptStageError(RuntimeError):
    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage


def _loopback_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class AttemptSandbox:
    def __init__(self, attempt: Attempt, host_profile_path: Path | None = None) -> None:
        self.attempt = attempt
        self.host_profile_path = host_profile_path or (
            ROOT.parent / "shared/host-profile.local.json"
        )
        self.host: HostProfile | None = None
        self.runner: FenceProcessRunner | None = None
        self.server: LocalQwenServer | None = None
        self.agent_profile_path = attempt.artifacts / "fence-agent.json"
        self.verifier_profile_path = attempt.artifacts / "fence-verifier.json"
        self.inference_profile_path = attempt.artifacts / "fence-inference.json"
        self.verifier_root = attempt.artifacts / "verifier"
        self.verifier_workspace = self.verifier_root / "verifier-workspace"
        self.scratch = attempt.artifacts / "scratch"
        self.pi_state = attempt.artifacts / "pi"
        self.port: int | None = None
        self._snapshot_ready = False
        self._metadata = {
            "provider": "fence",
            "fence_package_revision": "unavailable",
            "inference_package_revision": "unavailable",
            "agent_profile_sha256": "",
            "verifier_profile_sha256": "",
            "host_profile_sha256": "",
            "platform": platform.system(),
            "architecture": platform.machine(),
            "hardware": {
                "requested": True,
                "qualified": False,
                "offload_evidence": "",
            },
            "preflight": {"qualified": False, "capabilities": []},
            "cleanup": {"complete": False, "error": None},
        }
        attempt.sandbox = self
        attempt.sandbox_metadata = self._metadata

    def metadata(self) -> dict:
        return copy.deepcopy(self._metadata)

    async def start(self) -> None:
        stage = "preflight"
        try:
            host = load_host_profile(self.host_profile_path)
            self.host = host
            provider = host.provider_config("fence")
            self._metadata.update({
                "fence_package_revision": provider.package_revision,
                "inference_package_revision": host.inference_package_revision,
                "host_profile_sha256": hashlib.sha256(
                    self.host_profile_path.read_bytes()
                ).hexdigest(),
            })
            result = preflight(host)
            self._metadata["preflight"] = {
                "qualified": True,
                "capabilities": list(result.capabilities),
            }
            stage = "hardware"
            self.port = _loopback_port()
            self.scratch.mkdir(parents=True, exist_ok=True)
            self.pi_state.mkdir(parents=True, exist_ok=True)
            agent_request = ProfileRequest(
                phase="agent",
                trial_root=self.attempt.artifacts,
                workspace=self.attempt.workspace,
                verifier_root=self.verifier_root,
                scratch_root=self.scratch,
                pi_state=self.pi_state,
                inference_port=self.port,
                hardware=False,
            )
            verifier_request = ProfileRequest(
                phase="verifier",
                trial_root=self.attempt.artifacts,
                workspace=self.attempt.workspace,
                verifier_root=self.verifier_root,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=None,
                hardware=False,
            )
            inference_request = ProfileRequest(
                phase="inference",
                trial_root=self.attempt.artifacts,
                workspace=self.attempt.workspace,
                verifier_root=self.verifier_root,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=self.port,
                hardware=True,
            )
            self._metadata["agent_profile_sha256"] = write_profile(
                build_profile(agent_request, host), self.agent_profile_path
            )
            self._metadata["verifier_profile_sha256"] = write_profile(
                build_profile(verifier_request, host), self.verifier_profile_path
            )
            write_profile(
                build_profile(inference_request, host), self.inference_profile_path
            )
            write_pi_models(self.pi_state / "agent/models.json", self.port)
            self.runner = FenceProcessRunner(provider.executable)
            self.server = await LocalQwenServer.start(
                host,
                self.runner,
                self.inference_profile_path,
                self.attempt.artifacts,
                self.port,
            )
            self._metadata["hardware"] = {
                "requested": True,
                "qualified": True,
                "offload_evidence": self.server.offload_evidence,
            }
        except Exception as error:
            if isinstance(error, AttemptStageError):
                raise
            raise AttemptStageError(stage, str(error)) from error

    def _executable(self, name: str) -> Path:
        if self.host is None:
            raise AttemptStageError("preflight", "The host profile is not loaded")
        for path in self.host.toolchain_paths[name]:
            if path.is_file() and os.access(path, os.X_OK):
                return path
        raise AttemptStageError("preflight", f"No executable for toolchain {name}")

    def _base_environment(self) -> dict[str, str]:
        assert self.host is not None
        parents = sorted({
            str(path.parent)
            for paths in self.host.toolchain_paths.values()
            for path in paths
            if path.is_file()
        })
        return {
            "PATH": os.pathsep.join([*parents, "/usr/bin:/bin"]),
            "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    async def run_agent(self, instruction: str):
        try:
            if self.server is None or self.port is None:
                raise AttemptStageError("hardware", "Local inference is not ready")
            home = self.pi_state / "home"
            home.mkdir(parents=True, exist_ok=True)
            environment = self._base_environment()
            environment.update({
                "HOME": str(home),
                "TMPDIR": str(self.scratch),
                "PI_CODING_AGENT_DIR": str(self.pi_state / "agent"),
                "UV_PROJECT_ENVIRONMENT": str(self.scratch / "agent-venv"),
                "UV_CACHE_DIR": str(self.scratch / "uv-cache"),
            })
            request = CommandRequest(
                argv=(
                    str(self._executable("pi")),
                    "--print", "--mode", "json", "--no-session",
                    "--model", "satyrn-local/qwen3.8-27b",
                    "--no-extensions", "--no-skills", "--no-prompt-templates",
                    "--no-themes", "--no-context-files", "--no-approve", "--no-mcp",
                    "--tools", "read,bash,edit,write", "--thinking", "off", instruction,
                ),
                cwd=self.attempt.workspace,
                env=environment,
                profile_path=self.agent_profile_path,
                stdout_path=self.attempt.artifacts / "agent.trace.jsonl",
                stderr_path=self.attempt.artifacts / "agent.stderr.log",
                timeout_seconds=600,
            )
            assert self.runner is not None
            return await self.runner.run(request)
        except Exception as error:
            if isinstance(error, AttemptStageError):
                raise
            raise AttemptStageError("agent", str(error)) from error

    def _prepare_verifier_snapshot(self) -> None:
        if self._snapshot_ready:
            return
        self.verifier_root.mkdir(parents=True, exist_ok=True)
        for name in ("logs", "results", "tmp"):
            (self.verifier_root / name).mkdir(exist_ok=True)
        snapshot_agent_workspace(self.attempt.workspace, self.verifier_workspace)
        copy_declared_tree(SUITE / "grader", self.verifier_root / "grader_tests")
        self._snapshot_ready = True

    async def run_grader(self, node_id: str, index: int):
        try:
            self._prepare_verifier_snapshot()
            relative_node, separator, test_id = node_id.partition("::")
            relative = relative_node.removeprefix("grader_tests/")
            test_path = resolve_declared_path(
                self.verifier_root / "grader_tests", PurePath(relative)
            )
            target = str(test_path) + (separator + test_id if separator else "")
            environment = self._base_environment()
            environment.update({
                "HOME": str(self.verifier_root / "tmp"),
                "TMPDIR": str(self.verifier_root / "tmp"),
                "PYTHONPATH": os.pathsep.join(
                    str(path)
                    for path in self.host.toolchain_paths["python"]
                    if path.is_dir()
                ),
            })
            request = CommandRequest(
                argv=(
                    str(self._executable("python")),
                    "-m", "pytest", "-q", "-p", "no:cacheprovider", target,
                ),
                cwd=self.verifier_workspace,
                env=environment,
                profile_path=self.verifier_profile_path,
                stdout_path=self.attempt.artifacts / f"grader-{index}.stdout.log",
                stderr_path=self.attempt.artifacts / f"grader-{index}.stderr.log",
                timeout_seconds=60,
            )
            assert self.runner is not None
            return await self.runner.run(request)
        except Exception as error:
            if isinstance(error, AttemptStageError):
                raise
            raise AttemptStageError("verifier", str(error)) from error

    async def close(self) -> None:
        try:
            if self.server is not None:
                await self.server.close()
            self._metadata["cleanup"] = {"complete": True, "error": None}
        except Exception as error:
            self._metadata["cleanup"] = {"complete": False, "error": str(error)}
            raise AttemptStageError("cleanup", str(error)) from error
