"""Run one launcher inside Nono and write a structured worker result."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from nono_py import AccessMode, ProxyConfig, sandboxed_exec, start_proxy

from satyrn_nono.profile import capabilities_from_profile


def _launcher_runtime(scratch: Path) -> Path:
    scratch.mkdir(parents=True, exist_ok=True)
    runtime = Path(tempfile.mkdtemp(prefix="nono-runtime-", dir=scratch))
    package = runtime / "satyrn_nono"
    package.mkdir()
    source = Path(__file__).resolve().parent
    for name in ("__init__.py", "launcher.py"):
        shutil.copy2(source / name, package / name)
    return runtime


def _execute(request_path: Path) -> dict:
    request = json.loads(request_path.read_text())
    profile_path = Path(request["profile_path"])
    profile = json.loads(profile_path.read_text())
    proxy = None
    stage = "sandbox"
    result = {"exit_code": 125}
    try:
        if profile["network"]["mode"] == "proxy_only":
            stage = "proxy"
            proxy = start_proxy(
                ProxyConfig(allowed_hosts=profile["network"]["allowed_hosts"])
            )
        stage = "sandbox"
        capabilities = capabilities_from_profile(profile_path, proxy)
        capabilities.allow_file(str(request_path), AccessMode.READ)
        for key in ("stdout_path", "stderr_path", "process_group_path"):
            capabilities.allow_file(
                request[key], AccessMode.READ_WRITE
            )
        runtime = _launcher_runtime(Path(profile["scratch_root"]))
        environment = dict(request["env"])
        environment.update(profile.get("environment", {}))
        if proxy is not None:
            environment.update(proxy.sandbox_env())
        environment["NO_PROXY"] = ""
        environment["no_proxy"] = ""
        pythonpath = [str(runtime)]
        if request["env"].get("PYTHONPATH"):
            pythonpath.append(request["env"]["PYTHONPATH"])
        environment["PYTHONPATH"] = os.pathsep.join(pythonpath)
        command = [
            sys.executable,
            "-m",
            "satyrn_nono.launcher",
            str(request_path),
        ]
        executed = sandboxed_exec(
            capabilities,
            command,
            cwd=request["cwd"],
            env=list(environment.items()),
            inherit_env=False,
            enforcement_mode=profile["enforcement_mode"],
        )
        result = {"exit_code": executed.exit_code}
    except Exception as error:
        result = {
            "exit_code": 125,
            "error_stage": stage,
            "error": str(error),
        }
    finally:
        if proxy is not None:
            try:
                proxy.shutdown()
            except Exception as error:
                result = {
                    "exit_code": 125,
                    "error_stage": "proxy",
                    "error": str(error),
                }
    return result


def execute(request_path: Path) -> dict:
    result = _execute(request_path)
    request = json.loads(request_path.read_text())
    result_path = Path(request["result_path"])
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, sort_keys=True) + "\n")
    return result


if __name__ == "__main__":
    execute(Path(sys.argv[1]))
