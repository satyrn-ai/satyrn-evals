from __future__ import annotations

import asyncio
import contextlib
import json
import os
import signal
import socket
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import cast, override
from unittest.mock import patch

from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_evals.sandbox.inference import (
    LocalModelServer,
    _chat_payload,  # pyright: ignore[reportPrivateUsage]
    _with_driver_loader,  # pyright: ignore[reportPrivateUsage]
)
from satyrn_evals.sandbox.model_profile import ModelProfile, ModelSettings
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from tests.model_profile_helpers import model_settings
from tests.support import as_array, parse_json


class LauncherCommand:
    """One command that the Nono launcher started in its own session."""

    def __init__(self, process: asyncio.subprocess.Process) -> None:
        self._process = process
        self._started_at = datetime.now(UTC).isoformat()

    def exited(self) -> bool:
        return self._process.returncode is not None

    async def wait(self) -> CommandResult:
        exit_code = await self._process.wait()
        return CommandResult(
            exit_code=exit_code,
            started_at=self._started_at,
            finished_at=datetime.now(UTC).isoformat(),
            cleanup_error=None,
        )

    async def stop(self) -> None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self._process.pid, signal.SIGKILL)
        await self._process.wait()
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                os.killpg(self._process.pid, 0)
            except ProcessLookupError, PermissionError:
                return
            await asyncio.sleep(0.02)


class LauncherRunner:
    """Run one command through the Nono launcher without the sandbox."""

    def __init__(self) -> None:
        self.request: CommandRequest | None = None

    async def start(self, request: CommandRequest) -> LauncherCommand:
        self.request = request
        control = request.stdout_path.parent / "launcher"
        control.mkdir(parents=True, exist_ok=True)
        document: dict[str, JsonValue] = {
            "argv": list(request.argv),
            "cwd": str(request.cwd),
            "env": dict(request.env),
            "stdout_path": str(request.stdout_path),
            "stderr_path": str(request.stderr_path),
        }
        request_path = control / "request.json"
        request_path.write_text(json.dumps(document))
        environment = dict(request.env)
        environment.setdefault("PATH", os.environ.get("PATH", ""))
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "satyrn_evals.nono.launcher",
            str(request_path),
            env=environment,
            stdin=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        return LauncherCommand(process)

    async def run(self, request: CommandRequest) -> CommandResult:
        running = await self.start(request)
        return await running.wait()


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        # socket.getsockname is untyped in typeshed.
        address = cast("tuple[str, int]", sock.getsockname())
    return address[1]


# The formatter drops the parentheses of a two-name except clause, so the pair
# stays a name.
_UNREADABLE_PROCESS_STATE = (FileNotFoundError, ProcessLookupError, IndexError)


def process_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        return Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
    except _UNREADABLE_PROCESS_STATE:
        return False


class InferenceTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.profile = self.root / "inference.json"
        self.profile.write_text("{}")
        self.model = self.root / "model.gguf"
        self.model.write_bytes(b"model")
        self.runner = LauncherRunner()
        self.inference = self.root / "llama-server"

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def fake_server(
        self,
        mode: str = "ok",
        evidence: str = "auto",
        startup_delay: float = 0,
        version: str = "9190",
        version_line: str | None = None,
    ) -> None:
        script = """#!/usr/bin/env python3
import json
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

MODE = "__MODE__"
EVIDENCE = "__EVIDENCE__"
STARTUP_DELAY = __STARTUP_DELAY__
VERSION_LINE = "__VERSION_LINE__"
CHILD_PID_FILE = Path("__CHILD_PID_FILE__")
ARGV_FILE = Path("__ARGV_FILE__")
if "--version" in sys.argv:
    print(VERSION_LINE)
    raise SystemExit(0)
ARGV_FILE.write_text(json.dumps(sys.argv))
port = int(sys.argv[sys.argv.index("--port") + 1])
host = sys.argv[sys.argv.index("--host") + 1]
if MODE == "spawn":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    CHILD_PID_FILE.write_text(str(child.pid))
time.sleep(STARTUP_DELAY)
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()
    def do_POST(self):
        length = int(self.headers.get("content-length", "0"))
        self.rfile.read(length)
        if MODE == "http-error":
            self.send_response(500)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if MODE == "malformed":
            self.wfile.write(b'{"unexpected": true}')
        else:
            body = {"choices": [{"message": {"content": "SATYRN_LOCAL_OK"}}]}
            self.wfile.write(json.dumps(body).encode())
if EVIDENCE == "cuda":
    print("llm_load_tensors: offloaded 49/49 layers to GPU", file=sys.stderr, flush=True)
    print("llm_load_tensors: CUDA0 model buffer size", file=sys.stderr, flush=True)
elif EVIDENCE in ("cuda-two-cycles", "metal-two-cycles"):
    backend = "Metal0" if EVIDENCE == "metal-two-cycles" else "CUDA0"
    print("llm_load_tensors: offloaded 49/49 layers to GPU", file=sys.stderr, flush=True)
    print(f"llm_load_tensors: {backend} model buffer size =     0.00 MiB", file=sys.stderr, flush=True)
    print("llm_load_tensors: offloaded 49/49 layers to GPU", file=sys.stderr, flush=True)
    print(f"llm_load_tensors: {backend} model buffer size = 15339.44 MiB", file=sys.stderr, flush=True)
    print(f"llm_load_tensors: {backend} KV buffer size =  2048.00 MiB", file=sys.stderr, flush=True)
    for index in range(40):
        print(f"llm_load_tensors: {backend} filler line {index}", file=sys.stderr, flush=True)
elif EVIDENCE in ("runtime-error", "runtime-error-alive"):
    print(
        "0.10.590.345 E ggml_backend_cuda_buffer_type_alloc_buffer: "
        "allocating 2048.00 MiB on device 0: cudaMalloc failed: out of memory",
        file=sys.stderr,
        flush=True,
    )
    if EVIDENCE == "runtime-error":
        raise SystemExit(1)
elif EVIDENCE == "metal":
    print("llm_load_tensors: offloaded 49/49 layers to Metal", file=sys.stderr, flush=True)
HTTPServer((host, port), Handler).serve_forever()
"""
        script = script.replace("#!/usr/bin/env python3", "#!" + sys.executable, 1)
        default_evidence = "metal" if sys.platform == "darwin" else "cuda"
        selected_line = (
            version_line
            if version_line is not None
            else f"version: {version} (b64739ea393b3c9d07cc9907e0a611f707838051)"
        )
        replacements = {
            "__MODE__": mode,
            "__EVIDENCE__": default_evidence if evidence == "auto" else evidence,
            "__STARTUP_DELAY__": repr(startup_delay),
            "__VERSION_LINE__": selected_line,
            "__CHILD_PID_FILE__": str(self.root / "child.pid"),
            "__ARGV_FILE__": str(self.root / "argv.json"),
        }
        for key, value in replacements.items():
            script = script.replace(key, value)
        self.inference.write_text(script)
        self.inference.chmod(0o755)

    def host(self) -> HostProfile:
        return HostProfile(
            providers={"nono": NonoProviderConfig("0.16.0+satyrn.1")},
            inference_executable=self.inference,
            inference_package_revision="b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
            toolchain_paths={
                "pi": (),
                "python": (),
                "llama.cpp": (),
                "shell": (),
            },
            source_path=self.root / "host.json",
        )

    def model_profile(self, settings: ModelSettings | None = None) -> ModelProfile:
        """Return one model profile over the fixture weights."""
        return ModelProfile(
            settings=model_settings() if settings is None else settings,
            path=self.model,
            source_path=self.root / "model-profile.json",
            profile_sha256="e" * 64,
        )

    async def start(
        self,
        port: int,
        ready_timeout: float = 2,
        *,
        settings: ModelSettings | None = None,
    ) -> LocalModelServer:
        return await LocalModelServer.start(
            self.host(),
            self.model_profile(settings),
            self.runner,
            self.profile,
            self.root,
            port,
            ready_timeout_seconds=ready_timeout,
        )

    async def test_generation_and_command_configuration(self) -> None:
        self.fake_server()
        port = free_port()
        server = await self.start(port)
        try:
            request = self.runner.request
            self.assertIsNotNone(request)
            assert request is not None
            self.assertEqual(request.profile_path, self.profile)
            self.assertEqual(request.expose_ports, (port,))
            arguments = request.argv
            self.assertIn("-lv", arguments)
            self.assertEqual(arguments[arguments.index("-lv") + 1], "4")
            result = await server.generate("Return SATYRN_LOCAL_OK", 2)
            self.assertEqual(result.response_text, "SATYRN_LOCAL_OK")
            self.assertEqual(result.endpoint, f"http://127.0.0.1:{port}/v1")
            backend = "Metal" if sys.platform == "darwin" else "CUDA"
            self.assertIn(backend, result.offload_evidence)
            argv = as_array(parse_json((self.root / "argv.json").read_text()))
            self.assertIn("-ngl", argv)
            self.assertIn("all", argv)
            self.assertIn(str(self.model), argv)
            self.assertIn(str(self.model_profile().settings.context_window), argv)
        finally:
            await server.close()

    async def test_the_prism_server_revision_and_version_are_accepted(self) -> None:
        self.fake_server(
            version_line="version: 0.7.0-dev (build 12335, commit 2a9effa08)"
        )
        host = replace(
            self.host(),
            inference_package_revision="prism-b12335-2a9effa+2a9effa08",
        )
        port = free_port()
        server = await LocalModelServer.start(
            host,
            self.model_profile(),
            self.runner,
            self.profile,
            self.root,
            port,
            ready_timeout_seconds=2,
        )
        try:
            result = await server.generate("Return SATYRN_LOCAL_OK", 2)
            self.assertEqual(result.response_text, "SATYRN_LOCAL_OK")
        finally:
            await server.close()

    async def test_the_server_arguments_come_from_the_selected_model(self) -> None:
        """A selected model must reach the server arguments.

        The server serves the selected model, window, and seed, so a record that
        names the model cannot describe a window the server never served.
        """
        self.fake_server()
        settings = replace(
            model_settings(), id="pinned-model", context_window=1234, seed=7
        )
        server = await self.start(free_port(), settings=settings)
        try:
            request = self.runner.request
            assert request is not None
            arguments = request.argv
            self.assertEqual(arguments[arguments.index("--ctx-size") + 1], "1234")
            self.assertEqual(arguments[arguments.index("--seed") + 1], "7")
            self.assertEqual(arguments[arguments.index("--alias") + 1], "pinned-model")
        finally:
            await server.close()

    def test_the_chat_payload_comes_from_the_selected_model(self) -> None:
        """The chat payload must carry the selected sampling, not a copy."""
        settings = replace(
            model_settings(),
            id="pinned-model",
            max_output_tokens=64,
            seed=7,
            temperature=0.5,
            top_p=0.25,
        )

        payload = _chat_payload("hi", settings)

        self.assertEqual(
            payload,
            {
                "model": "pinned-model",
                "messages": [{"role": "user", "content": "hi"}],
                "temperature": 0.5,
                "top_p": 0.25,
                "max_tokens": 64,
                "seed": 7,
            },
        )

    def test_declared_cuda_driver_uses_explicit_elf_library_path(self) -> None:
        driver = self.root / "driver"
        (driver / "lib").mkdir(parents=True)
        (driver / "lib/libcuda.so.1").touch()
        host = self.host()
        host.toolchain_paths["llama.cpp"] = (driver,)
        with patch(
            "satyrn_evals.sandbox.inference._elf_interpreter",
            return_value=Path("/glibc/ld-linux-x86-64.so.2"),
        ):
            argv = _with_driver_loader(host, (str(self.inference), "--version"))
        self.assertEqual(
            argv,
            (
                "/glibc/ld-linux-x86-64.so.2",
                "--library-path",
                str(driver / "lib"),
                str(self.inference),
                "--version",
            ),
        )

    async def test_readiness_timeout_cleans_server(self) -> None:
        self.fake_server(startup_delay=5)
        port = free_port()
        with self.assertRaisesRegex(RuntimeError, "readiness"):
            await self.start(port, ready_timeout=0.2)
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(("127.0.0.1", port)), 0)

    async def test_occupied_port_is_rejected(self) -> None:
        self.fake_server()
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            # socket.getsockname is untyped in typeshed.
            address = cast("tuple[str, int]", listener.getsockname())
            port = address[1]
            with self.assertRaisesRegex(RuntimeError, "occupied"):
                await self.start(port, ready_timeout=0.2)

    async def test_non_200_response_is_an_inference_error(self) -> None:
        self.fake_server(mode="http-error")
        server = await self.start(free_port())
        try:
            with self.assertRaisesRegex(RuntimeError, "500"):
                await server.generate("test", 2)
        finally:
            await server.close()

    async def test_malformed_response_is_an_inference_error(self) -> None:
        self.fake_server(mode="malformed")
        server = await self.start(free_port())
        try:
            with self.assertRaisesRegex(RuntimeError, "response"):
                await server.generate("test", 2)
        finally:
            await server.close()

    async def test_offload_evidence_reports_the_loaded_model_buffer(self) -> None:
        evidence = "metal-two-cycles" if sys.platform == "darwin" else "cuda-two-cycles"
        self.fake_server(evidence=evidence)
        port = free_port()
        server = await self.start(port, ready_timeout=5)
        try:
            self.assertIn("15339.44", server.offload_evidence)
            self.assertIn("model buffer", server.offload_evidence)
        finally:
            await server.close()

    async def test_readiness_failure_reports_the_runtime_error(self) -> None:
        self.fake_server(evidence="runtime-error-alive")
        port = free_port()
        with self.assertRaisesRegex(RuntimeError, "readiness failed.*out of memory"):
            await self.start(port, ready_timeout=0.3)

    async def test_early_runtime_exit_fails_before_the_readiness_timeout(self) -> None:
        self.fake_server(evidence="runtime-error")
        port = free_port()
        started = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, "out of memory"):
            await self.start(port, ready_timeout=3)
        self.assertLess(time.monotonic() - started, 1.5)

    async def test_missing_offload_evidence_fails_and_cleans_up(self) -> None:
        self.fake_server(evidence="none")
        port = free_port()
        with self.assertRaisesRegex(RuntimeError, "offload"):
            await self.start(port, ready_timeout=0.3)
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(("127.0.0.1", port)), 0)

    async def test_cancellation_during_loading_cleans_up(self) -> None:
        self.fake_server(startup_delay=5)
        port = free_port()
        starting = asyncio.create_task(self.start(port, ready_timeout=5))
        await asyncio.sleep(0.1)
        starting.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await starting
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(("127.0.0.1", port)), 0)

    async def test_close_stops_server_descendants(self) -> None:
        self.fake_server(mode="spawn")
        port = free_port()
        server = await self.start(port)
        child = int((self.root / "child.pid").read_text())
        await server.close()
        deadline = time.monotonic() + 2
        while process_exists(child) and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        self.assertFalse(process_exists(child))
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(("127.0.0.1", port)), 0)

    async def test_standard_short_source_commit_is_accepted(self) -> None:
        self.fake_server()
        self.inference.write_text(
            self.inference.read_text().replace(
                "b64739ea393b3c9d07cc9907e0a611f707838051", "b64739e"
            )
        )
        server = await self.start(free_port())
        await server.close()

    async def test_inference_version_mismatch_stops_startup(self) -> None:
        self.fake_server(version="9189")
        with self.assertRaisesRegex(RuntimeError, "version"):
            await self.start(free_port(), ready_timeout=0.2)

    async def test_metal_offload_evidence_is_accepted(self) -> None:
        self.fake_server(evidence="metal")
        with patch(
            "satyrn_evals.sandbox.inference.platform.system", return_value="Darwin"
        ):
            server = await self.start(free_port())
            try:
                result = await server.generate("test", 2)
                self.assertIn("Metal", result.offload_evidence)
            finally:
                await server.close()


if __name__ == "__main__":
    unittest.main()
