"""Serve and validate the selected local model in a selected sandbox."""

from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pydantic import BaseModel, Field, ValidationError

from satyrn_evals.sandbox.pinned import pinned_block, pinned_string
from satyrn_evals.sandbox.process import CommandRequest, ProcessRunner, RunningCommand

HTTP_OK: int = 200
MAX_PORT: int = 65535

if TYPE_CHECKING:
    from http.client import HTTPResponse

    from satyrn_evals.runtime.json import JsonValue
    from satyrn_evals.sandbox.contract import HostProfile
    from satyrn_evals.sandbox.model_profile import ModelProfile, ModelSettings


@dataclass(frozen=True)
class InferenceResult:
    endpoint: str
    response_text: str
    runtime_log: Path
    offload_evidence: str


class _ResponseMessage(BaseModel):
    content: str


class _ResponseChoice(BaseModel):
    message: _ResponseMessage


class _ChatResponse(BaseModel):
    """The one response shape the server must return."""

    choices: list[_ResponseChoice] = Field(min_length=1)


def _chat_payload(prompt: str, model: ModelSettings) -> dict[str, JsonValue]:
    """Return one deterministic chat completion request for the selected model."""
    message: dict[str, JsonValue] = {"role": "user", "content": prompt}
    return model.chat_payload([message])


def _http_request(
    url: str,
    timeout: float,
    payload: dict[str, JsonValue] | None = None,
) -> tuple[int, bytes]:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(  # noqa: S310 - the caller passes a loopback URL
        url,
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method="POST" if data is not None else "GET",
    )
    try:
        # urllib.request.urlopen is untyped in typeshed.
        response = cast(
            "HTTPResponse",
            urllib.request.urlopen(request, timeout=timeout),  # noqa: S310
        )
        with response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        body = error.read()
        error.close()
        return error.code, body


def _driver_libraries(host: HostProfile) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            str(path / "lib")
            for path in host.toolchain_paths["llama.cpp"]
            if path.is_dir() and (path / "lib/libcuda.so.1").exists()
        )
    )


def _elf_interpreter(executable: Path) -> Path | None:
    result = subprocess.run(  # noqa: S603 - readelf is a host toolchain tool
        ["readelf", "-l", str(executable)],  # noqa: S607 - a host toolchain tool
        text=True,
        capture_output=True,
        check=False,
    )
    match = re.search(r"Requesting program interpreter: ([^]]+)", result.stdout)
    return Path(match.group(1)) if match else None


def _with_driver_loader(host: HostProfile, argv: tuple[str, ...]) -> tuple[str, ...]:
    libraries = _driver_libraries(host)
    if not libraries:
        return argv
    interpreter = _elf_interpreter(host.inference_executable)
    if interpreter is None:
        raise RuntimeError("The CUDA server has no readable ELF interpreter")
    return (
        str(interpreter),
        "--library-path",
        os.pathsep.join(libraries),
        *argv,
    )


def _buffer_peaks(text: str, backend: str) -> list[str]:
    """Report the largest device buffer sizes in the runtime log.

    The runtime logs an empty load cycle before the real one, and long logs
    push the real load out of a short evidence window. The peak keeps the
    loaded sizes visible in either case.
    """
    peaks: list[str] = []
    for label in ("model", "KV", "compute"):
        values = re.findall(
            rf"{backend}\w*\s+{label} buffer size =\s*([0-9.]+) MiB", text
        )
        if values:
            peaks.append(f"{label} buffer peak = {max(values, key=float)} MiB")
    return peaks


def _prepare_trial_root(trial_root: Path) -> tuple[Path, Path]:
    """Create the trial root, its scratch directory, and its home directory."""
    trial_root.mkdir(parents=True, exist_ok=True)
    scratch = trial_root / "scratch"
    home = trial_root / "home"
    scratch.mkdir(exist_ok=True)
    home.mkdir(exist_ok=True)
    return scratch, home


@dataclass(frozen=True)
class InferencePackage:
    """One pinned inference server package and its version-match tokens."""

    name: str
    revision: str
    match_tokens: tuple[str, ...]


def _inference_packages() -> tuple[InferencePackage, ...]:
    llama = pinned_block("llama_cpp")
    llama_version = pinned_string(llama, "version")
    llama_commit = pinned_string(llama, "source_commit")
    prism = pinned_block("prism_llama_cpp")
    prism_version = pinned_string(prism, "version")
    prism_commit = pinned_string(prism, "source_commit")
    return (
        InferencePackage(
            name="llama_cpp",
            revision=f"{llama_version}+{llama_commit}",
            match_tokens=(llama_version.lstrip("b"), llama_commit[:7]),
        ),
        InferencePackage(
            name="prism_llama_cpp",
            revision=f"{prism_version}+{prism_commit}",
            match_tokens=(pinned_string(prism, "build"), prism_commit),
        ),
    )


def expected_inference_package_revision() -> str:
    """Return the default upstream inference package revision from SOURCE.json."""
    return _inference_packages()[0].revision


def expected_inference_package_revisions() -> tuple[str, ...]:
    """Return every pinned inference package revision from SOURCE.json."""
    return tuple(package.revision for package in _inference_packages())


def identify_inference_package(executable: Path) -> InferencePackage:
    """Return the pinned package whose version output matches one executable."""
    result = subprocess.run(  # noqa: S603 - the host profile names the executable
        [str(executable), "--version"],
        text=True,
        capture_output=True,
        check=False,
    )
    output = result.stdout + result.stderr
    if result.returncode != 0:
        raise ValueError(f"inference version probe exit {result.returncode}")
    for package in _inference_packages():
        if all(token in output for token in package.match_tokens):
            return package
    raise ValueError("inference version or source commit does not match SOURCE.json")


class LocalModelServer:
    def __init__(
        self,
        running: RunningCommand,
        trial_root: Path,
        runtime_log: Path,
        port: int,
        model: ModelSettings,
    ) -> None:
        self._running = running
        self._trial_root = trial_root
        self._runtime_log = runtime_log
        self._port = port
        self._model = model
        self._closed = False
        self.endpoint = f"http://127.0.0.1:{port}/v1"
        self.offload_evidence = ""

    @staticmethod
    def _check_package(host: HostProfile) -> None:
        if not host.inference_executable.is_absolute():
            raise ValueError("inference_executable must be absolute")
        try:
            package = identify_inference_package(host.inference_executable)
        except ValueError as error:
            raise RuntimeError(str(error)) from error
        if host.inference_package_revision != package.revision:
            raise RuntimeError("inference package revision mismatch")

    @staticmethod
    def _check_port(port: int) -> None:
        if not 1 <= port <= MAX_PORT:
            raise ValueError(f"Invalid loopback port: {port}")
        with socket.socket() as listener:
            try:
                listener.bind(("127.0.0.1", port))
            except OSError as error:
                raise RuntimeError(f"loopback port {port} is occupied") from error

    @classmethod
    async def start(  # noqa: PLR0913, PLR0917 - the start inputs are one request
        cls,
        host: HostProfile,
        model: ModelProfile,
        runner: ProcessRunner,
        profile_path: Path,
        trial_root: Path,
        port: int,
        ready_timeout_seconds: float = 300.0,
    ) -> LocalModelServer:
        cls._check_port(port)
        cls._check_package(host)
        scratch, home = _prepare_trial_root(trial_root)
        stdout_path = trial_root / "inference.stdout.log"
        stderr_path = trial_root / "inference.stderr.log"
        environment = {
            "PATH": str(host.inference_executable.parent)
            + os.pathsep
            + "/usr/bin:/bin",
            "HOME": str(home),
            "TMPDIR": str(scratch),
        }
        request = CommandRequest(
            argv=_with_driver_loader(
                host,
                (
                    str(host.inference_executable),
                    "--model",
                    str(model.path),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "-ngl",
                    "all",
                    "-lv",
                    "4",
                    "--reasoning",
                    "off",
                    "--chat-template-kwargs",
                    '{"enable_thinking": false}',
                    *model.settings.server_arguments(),
                ),
            ),
            cwd=trial_root,
            env=environment,
            profile_path=profile_path,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
            timeout_seconds=max(ready_timeout_seconds + 3600, 3660),
            expose_ports=(port,),
        )
        running = await runner.start(request)
        server = cls(running, trial_root, stderr_path, port, model.settings)
        try:
            await server._wait_ready(ready_timeout_seconds)
        except asyncio.CancelledError:
            cleanup = asyncio.create_task(server.close())
            while not cleanup.done():
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    continue
            await cleanup
            raise
        except Exception:
            await server.close()
            raise
        server.offload_evidence = server._offload_evidence()
        return server

    def _offload_evidence(self) -> str:
        text = (
            self._runtime_log.read_text(errors="replace")
            if self._runtime_log.exists()
            else ""
        )
        lines = [
            line
            for line in text.splitlines()
            if re.search(r"offload|CUDA|Metal", line, re.IGNORECASE)
        ]
        backend = "Metal" if platform.system() == "Darwin" else "CUDA"
        has_backend = any(backend.lower() in line.lower() for line in lines)
        has_offload = any("offload" in line.lower() for line in lines)
        if not has_backend or not has_offload:
            raise RuntimeError(f"missing {backend} GPU offload evidence")
        return "\n".join([*_buffer_peaks(text, backend), *lines[-30:]])

    async def _wait_ready(self, timeout_seconds: float) -> None:
        deadline = time.monotonic() + timeout_seconds
        last_error = "server did not become ready"
        while time.monotonic() < deadline:
            if self._running.exited():
                result = await self._running.wait()
                raise RuntimeError(
                    "inference server exited before it was ready: "
                    f"exit {result.exit_code}{self._runtime_failure_detail()}"
                )
            try:
                status, _ = await asyncio.to_thread(
                    _http_request,
                    f"http://127.0.0.1:{self._port}/health",
                    min(1.0, max(timeout_seconds, 0.01)),
                )
                if status == HTTP_OK:
                    self._offload_evidence()
                    return
                last_error = f"health endpoint returned {status}"
            except (OSError, urllib.error.URLError) as error:
                last_error = str(error)
            except RuntimeError as error:
                last_error = str(error)
            await asyncio.sleep(0.1)
        raise RuntimeError(
            f"inference readiness failed: {last_error}{self._runtime_failure_detail()}"
        )

    def _runtime_failure_detail(self) -> str:
        """Return the runtime's last error lines so a start failure is legible."""
        try:
            lines = self._runtime_log.read_text(errors="replace").splitlines()
        except OSError:
            return ""
        errors = [line for line in lines if " E " in line or "error" in line.lower()]
        if not errors:
            return ""
        return "; runtime log: " + " | ".join(errors[-3:])

    async def generate(self, prompt: str, timeout_seconds: float) -> InferenceResult:
        if self._closed:
            raise RuntimeError("The inference server is closed")
        status, body = await asyncio.to_thread(
            _http_request,
            self.endpoint + "/chat/completions",
            timeout_seconds,
            _chat_payload(prompt, self._model),
        )
        if status != HTTP_OK:
            raise RuntimeError(f"inference HTTP status {status}: {body[:500]!r}")
        try:
            response = _ChatResponse.model_validate_json(body)
        except ValidationError as error:
            raise RuntimeError(
                f"malformed inference response: {body[:500]!r}"
            ) from error
        text = response.choices[0].message.content
        if not text:
            raise RuntimeError("malformed inference response: missing response text")
        return InferenceResult(
            endpoint=self.endpoint,
            response_text=text,
            runtime_log=self._runtime_log,
            offload_evidence=self._offload_evidence(),
        )

    async def close(self) -> None:
        if self._closed:
            return
        await self._running.stop()
        result = await self._running.wait()
        self._closed = True
        if result.cleanup_error is not None:
            raise RuntimeError(f"inference cleanup failed: {result.cleanup_error}")
