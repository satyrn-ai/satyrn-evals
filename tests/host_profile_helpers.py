"""Shared builders for the host-profile command tests."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.sandbox.pinned import model_pin

INFERENCE_REVISION: str = "b9190+b64739ea393b3c9d07cc9907e0a611f707838051"


@dataclass(frozen=True)
class HostProfileCommand:
    """The paths and values of one temporary toolchain fragment."""

    fragment: Path
    model: Path
    output: Path
    pi_executable: Path
    inference_executable: Path
    grader_python: Path
    grader_pyvenv_cfg: Path
    grader_site_packages: Path
    toolchain_paths: dict[str, tuple[Path, ...]]
    revisions: dict[str, str]
    model_sha256: str

    def expected_toolchain_paths(self) -> dict[str, tuple[Path, ...]]:
        """Return the profile paths with the grader paths before the fragment paths."""
        paths = dict(self.toolchain_paths)
        paths["python"] = (
            self.grader_python,
            self.grader_pyvenv_cfg,
            self.grader_site_packages,
            *paths["python"],
        )
        return paths


def write_executable(path: Path, script: str) -> None:
    path.write_text(script)
    path.chmod(0o755)


def prepare_host_profile_command(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    model_path: Path | None = None,
    pi_version: str = "1.10.0",
    revision_overrides: dict[str, str] | None = None,
) -> HostProfileCommand:
    """Write a fragment and executable stubs for one host-profile command test."""
    work = tmp_path / "host-profile-command"
    work.mkdir()
    pi_executable = work / "pi"
    write_executable(
        pi_executable,
        '#!/bin/sh\nprintf "%s\\n" "' + pi_version + '"\n',
    )
    inference_executable = work / "llama-server"
    write_executable(inference_executable, "#!/bin/sh\nexit 0\n")
    toolchains = work / "toolchains"
    toolchains.mkdir()
    python_executable = toolchains / "python"
    shell_executable = toolchains / "shell"
    node_executable = toolchains / "node"
    for executable in (python_executable, shell_executable, node_executable):
        write_executable(executable, "#!/bin/sh\nexit 0\n")
    llama_root = toolchains / "llama.cpp"
    llama_root.mkdir()
    grader_venv = work / "grader-venv"
    grader_python = grader_venv / "bin" / "python"
    grader_python.parent.mkdir(parents=True)
    write_executable(grader_python, "#!/bin/sh\nexit 0\n")
    grader_pyvenv_cfg = grader_venv / "pyvenv.cfg"
    grader_pyvenv_cfg.write_text("home = /usr/bin\n")
    grader_site_packages = grader_venv / "lib" / "python3.14" / "site-packages"
    grader_site_packages.mkdir(parents=True)
    toolchain_paths: dict[str, tuple[Path, ...]] = {
        "pi": (pi_executable,),
        "python": (python_executable,),
        "llama.cpp": (inference_executable, llama_root),
        "shell": (shell_executable,),
        "node": (node_executable,),
    }
    revisions: dict[str, str] = {
        "pi": "1.10.0",
        "nono": "0.16.0",
        "inference": INFERENCE_REVISION,
    }
    if revision_overrides is not None:
        revisions.update(revision_overrides)
    fragment_path = work / "toolchain.json"
    fragment_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "platform": "x86_64-linux",
                "revisions": revisions,
                "inference_executable": str(inference_executable),
                "toolchain_paths": {
                    name: [str(path) for path in paths]
                    for name, paths in toolchain_paths.items()
                },
            }
        )
        + "\n"
    )
    monkeypatch.setenv("SATYRN_DEVENV_TOOLCHAIN", str(fragment_path))
    monkeypatch.setenv("SATYRN_GRADER_VENV", str(grader_venv))
    fixture_profile = cast("dict[str, object]", json.loads(host_profile.read_text()))
    fixture_sha256 = cast("str", fixture_profile["model_sha256"])
    fixture_model = Path(cast("str", fixture_profile["model_path"]))
    monkeypatch.setattr(
        "satyrn_evals.sandbox.pinned.model_pin",
        lambda: replace(model_pin(), sha256=fixture_sha256),
    )
    return HostProfileCommand(
        fragment=fragment_path,
        model=fixture_model if model_path is None else model_path,
        output=work / "generated-host-profile.json",
        pi_executable=pi_executable,
        inference_executable=inference_executable,
        grader_python=grader_python,
        grader_pyvenv_cfg=grader_pyvenv_cfg,
        grader_site_packages=grader_site_packages,
        toolchain_paths=toolchain_paths,
        revisions=revisions,
        model_sha256=fixture_sha256,
    )
