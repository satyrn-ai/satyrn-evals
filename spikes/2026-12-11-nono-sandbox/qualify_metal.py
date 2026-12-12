"""Qualify local Qwen Metal inference through the real Nono SDK."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from nono_py import ProxyConfig, start_proxy

from nono_support import (
    base_capabilities,
    child_environment,
    descendant_process_groups,
    execute_python,
    signal_process_groups,
)

PINNED_MODEL_SHA256 = "f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d"
PINNED_LLAMA_BUILD = "9190"
PINNED_LLAMA_COMMIT = "b64739ea393b3c9d07cc9907e0a611f707838051"
MARKER = "SATYRN_METAL_OK"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def host_facts() -> dict[str, str]:
    def run(*command: str) -> str:
        result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
        return result.stdout.strip()

    facts = {
        "platform": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
    }
    for key, command in (
        ("macos_product_version", ("sw_vers", "-productVersion")),
        ("macos_build_version", ("sw_vers", "-buildVersion")),
    ):
        if value := run(*command):
            facts[key] = value
    if model := run("sysctl", "-n", "machdep.cpu.brand_string"):
        facts["cpu"] = model
    hardware = run("system_profiler", "SPHardwareDataType")
    for line in hardware.splitlines():
        if ":" in line and (name := line.split(":", 1)[0].strip()) in ("Model Name", "Model Identifier", "Chip", "Memory"):
            facts[name.lower().replace(" ", "_")] = line.split(":", 1)[1].strip()
    return facts


def health(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def generate(workspace: Path, scratch: Path, state: Path, proxy, port: int) -> tuple[int, bytes, bytes]:
    caps = base_capabilities(workspace, scratch, state)
    caps.proxy_only(proxy)
    environment = child_environment(scratch, state)
    environment.update(dict(proxy.sandbox_env()))
    environment["NO_PROXY"] = ""
    environment["no_proxy"] = ""
    payload = {
        "model": "qwen3.8-27b",
        "messages": [{"role": "user", "content": f"Reply with exactly {MARKER}"}],
        "temperature": 0,
        "top_p": 1,
        "max_tokens": 64,
        "seed": 1,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    code = """import json,sys,urllib.request
payload = json.loads(sys.argv[1])
request = urllib.request.Request(
    sys.argv[2], data=json.dumps(payload).encode(),
    headers={'Content-Type': 'application/json'}, method='POST',
)
with urllib.request.urlopen(request, timeout=300) as response:
    body = json.loads(response.read())
print(body['choices'][0]['message']['content'].strip())
"""
    result = execute_python(
        caps,
        code,
        json.dumps(payload),
        f"http://127.0.0.1:{port}/v1/chat/completions",
        cwd=workspace,
        env=environment,
        timeout=310,
    )
    return result.exit_code, result.stdout, result.stderr


def probe_facts(text: str) -> dict[str, str]:
    facts = {}
    for line in text.splitlines():
        if not line.startswith("probe="):
            continue
        body = line[len("probe="):]
        if "=" in body:
            key, value = body.split("=", 1)
            facts[key] = value
    return facts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("host_profile", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    host = json.loads(args.host_profile.read_text())
    model = Path(host["model_path"])
    model_digest = sha256_file(model)
    record: dict = {
        "schema_version": 1,
        "kind": "nono-metal-qualification",
        "nono_py": "0.16.0",
        "inference_package_revision": host["inference_package_revision"],
        "model_sha256": model_digest,
        "model_sha256_pinned": model_digest == PINNED_MODEL_SHA256,
        "host": host_facts(),
        "status": "failed",
    }
    if model_digest != host["model_sha256"]:
        record["status"] = "error"
        record["error"] = (
            f"model digest mismatch: local {model_digest} does not equal "
            f"profile {host['model_sha256']}"
        )
        print(json.dumps(record, indent=2))
        return 2
    version = subprocess.run(
        [host["inference_executable"], "--version"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=True,
    ).stdout.strip()
    record["inference_version"] = version
    if PINNED_LLAMA_BUILD not in version or PINNED_LLAMA_COMMIT[:7] not in version:
        record["status"] = "error"
        record["error"] = f"inference version mismatch: {version}"
        print(json.dumps(record, indent=2))
        return 2
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="satyrn-nono-metal-") as temporary:
        root = Path(temporary)
        workspace = root / "workspace"
        scratch = root / "scratch"
        state = root / "state"
        for path in (workspace, scratch, state):
            path.mkdir(parents=True)
        worker = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("metal_worker.py")), str(args.host_profile), str(root), str(port)],
            cwd=Path(__file__).parent,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        groups: set[int] = set()
        proxy = None
        try:
            deadline = time.monotonic() + 900
            while time.monotonic() < deadline and worker.poll() is None and not health(port):
                time.sleep(0.25)
            if not health(port):
                raise RuntimeError(f"Qwen readiness failed; worker status {worker.poll()}")
            groups = descendant_process_groups(worker.pid)
            proxy = start_proxy(ProxyConfig(allowed_hosts=["127.0.0.1", "localhost"]))
            responses = []
            for _ in range(2):
                exit_code, stdout, stderr = generate(workspace, scratch, state, proxy, port)
                if exit_code != 0:
                    raise RuntimeError(f"sandboxed generation failed: {stderr.decode(errors='replace')[-2000:]}")
                responses.append(stdout.decode().strip())
            record["responses"] = {
                "marker_present": [MARKER in value for value in responses],
                "identical": responses[0] == responses[1],
                "sha256": [sha256_bytes(value.encode()) for value in responses],
            }
            if responses[0] != responses[1] or MARKER not in responses[0]:
                raise RuntimeError("deterministic response mismatch")
        except Exception as error:
            record["error"] = str(error)
        finally:
            if proxy is not None:
                proxy.shutdown()
            worker_groups = groups or descendant_process_groups(worker.pid)
            signal_process_groups(worker_groups - {worker.pid}, signal.SIGTERM)
            try:
                worker.wait(timeout=15)
            except subprocess.TimeoutExpired:
                signal_process_groups(worker_groups, signal.SIGKILL)
                worker.wait(timeout=10)
            worker_output = worker.communicate()
        remaining = sorted(
            pid for pid in descendant_process_groups(worker.pid) if pid != worker.pid
        )
        record["worker_exit_code"] = worker.returncode
        record["worker_output"] = [
            part.decode(errors="replace")[-2000:] for part in worker_output
        ]
        record["remaining_process_groups"] = remaining
        exit_path = root / "server.exit_code"
        record["server_exit_code"] = int(exit_path.read_text()) if exit_path.exists() else None
        probe_text = ""
        probe_path = root / "metal_probe.log"
        if probe_path.exists():
            probe_text = probe_path.read_text()
        record["metal_probe"] = probe_facts(probe_text)
        logs = b""
        for name in ("server.stdout.log", "server.stderr.log"):
            path = root / name
            if path.exists():
                logs += path.read_bytes()
        if debug_path := os.environ.get("SATYRN_NONO_DEBUG_LOG"):
            Path(debug_path).write_bytes(logs)
            if probe_text:
                Path(debug_path).with_suffix(".probe.log").write_text(probe_text)
        text = logs.decode(errors="replace")
        record["runtime_log_sha256"] = sha256_bytes(logs)
        placement = [
            line for line in text.splitlines()
            if any(term in line.lower() for term in ("offload", "load_tensors", "mtl0 model buffer", "metal_init"))
        ]
        record["tensor_placement"] = placement[-30:]
        passed = (
            "error" not in record
            and record.get("responses", {}).get("identical") is True
            and all(record.get("responses", {}).get("marker_present", []))
            and record["metal_probe"].get("supports_family_metal4") == "true"
            and record["metal_probe"].get("ggml_has_tensor") == "true"
            and any("offloaded" in line and "/" in line for line in placement)
            and not any("CPU model buffer size = " in line and not line.strip().endswith("0.00 MiB") for line in placement)
            and record["server_exit_code"] == 0
            and not remaining
        )
        if not record["model_sha256_pinned"]:
            record["status"] = "unqualified"
            record["qualification_note"] = (
                "the local model file does not have the pinned digest, so this run "
                "cannot qualify the macOS gate"
            )
        else:
            record["status"] = "passed" if passed else "failed"
    print(json.dumps(record, indent=2))
    if record["status"] == "unqualified" and args.output.parent.name == "evidence":
        print(f"refusing to write {args.output}: result is unqualified", file=sys.stderr)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + "\n")
    return 0 if record["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
