"""Prove the host-profile command: fragment checks and atomic writes."""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.cli import main
from satyrn_evals.runtime.verifier import verifier_environment
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.pinned import model_pin
from satyrn_evals.sandbox.toolchain import toolchain_executable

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


def _write_executable(path: Path, script: str) -> None:
    path.write_text(script)
    path.chmod(0o755)


def _failing_write_profile(_profile: object, destination: Path) -> str:
    destination.write_bytes(b"partial host profile bytes\n")
    raise OSError("simulated partial write")


@pytest.fixture
def umask_022() -> Iterator[None]:
    previous = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(previous)


def _prepare_host_profile_command(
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
    _write_executable(
        pi_executable,
        '#!/bin/sh\nprintf "%s\\n" "' + pi_version + '"\n',
    )
    inference_executable = work / "llama-server"
    _write_executable(inference_executable, "#!/bin/sh\nexit 0\n")
    toolchains = work / "toolchains"
    toolchains.mkdir()
    python_executable = toolchains / "python"
    shell_executable = toolchains / "shell"
    node_executable = toolchains / "node"
    for executable in (python_executable, shell_executable, node_executable):
        _write_executable(executable, "#!/bin/sh\nexit 0\n")
    llama_root = toolchains / "llama.cpp"
    llama_root.mkdir()
    grader_venv = work / "grader-venv"
    grader_python = grader_venv / "bin" / "python"
    grader_python.parent.mkdir(parents=True)
    _write_executable(grader_python, "#!/bin/sh\nexit 0\n")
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


def test_host_profile_command_writes_a_schema_two_profile_from_the_fragment(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    lines = captured.out.strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == {
        "host_profile": str(setup.output.resolve()),
    }
    profile = cast("dict[str, object]", json.loads(setup.output.read_text()))
    assert profile["schema_version"] == 2
    assert profile["providers"] == {"nono": {"package_revision": "0.16.0"}}
    assert profile["inference_executable"] == str(setup.inference_executable)
    assert profile["inference_package_revision"] == setup.revisions["inference"]
    assert profile["model_path"] == str(setup.model)
    assert profile["model_sha256"] == setup.model_sha256
    assert profile["toolchain_paths"] == {
        name: [str(path) for path in paths]
        for name, paths in setup.expected_toolchain_paths().items()
    }
    assert "model_id" not in profile
    loaded = load_host_profile(setup.output)
    assert loaded.providers["nono"].package_revision == "0.16.0"
    assert loaded.inference_executable == setup.inference_executable
    assert loaded.inference_package_revision == setup.revisions["inference"]
    assert loaded.model_path == setup.model
    assert loaded.model_sha256 == setup.model_sha256
    assert loaded.toolchain_paths == setup.expected_toolchain_paths()


def test_host_profile_command_orders_the_grader_python_paths(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 0
    assert capsys.readouterr().err == ""
    profile = cast("dict[str, object]", json.loads(setup.output.read_text()))
    toolchain_paths = cast("dict[str, list[str]]", profile["toolchain_paths"])
    assert toolchain_paths["python"] == [
        str(setup.grader_python),
        str(setup.grader_pyvenv_cfg),
        str(setup.grader_site_packages),
        *[str(path) for path in setup.toolchain_paths["python"]],
    ]
    loaded = load_host_profile(setup.output)
    assert toolchain_executable(loaded, "python") == setup.grader_python
    environment = verifier_environment(
        loaded,
        setup.output.parent / "verifier-root",
        setup.output.parent / "verifier-workspace",
    )
    pythonpath = environment["PYTHONPATH"].split(os.pathsep)
    assert str(setup.grader_site_packages) in pythonpath
    assert str(setup.grader_pyvenv_cfg) not in pythonpath


@pytest.mark.parametrize("value", [None, ""], ids=["absent", "empty"])
def test_host_profile_command_requires_the_grader_venv_variable(
    value: str | None,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    if value is None:
        monkeypatch.delenv("SATYRN_GRADER_VENV")
    else:
        monkeypatch.setenv("SATYRN_GRADER_VENV", value)

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "satyrn-evals: SATYRN_GRADER_VENV must name the devenv grader environment\n"
    )
    assert not setup.output.exists()


def test_host_profile_command_refuses_a_relative_grader_venv(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    monkeypatch.setenv("SATYRN_GRADER_VENV", "grader-venv")

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "satyrn-evals: SATYRN_GRADER_VENV must be an absolute path: grader-venv\n"
    )
    assert not setup.output.exists()


@pytest.mark.parametrize(
    ("problem", "expected_error"),
    [
        ("absent-python", "The grader environment lacks an executable bin/python"),
        (
            "non-executable-python",
            "The grader environment lacks an executable bin/python",
        ),
        (
            "absent-pyvenv-cfg",
            "The grader environment lacks the pyvenv.cfg file",
        ),
        (
            "directory-pyvenv-cfg",
            "The grader environment lacks the pyvenv.cfg file",
        ),
        (
            "absent-site-packages",
            "The grader environment lacks the Python site-packages directory",
        ),
    ],
)
def test_host_profile_command_refuses_an_incomplete_grader_venv(
    problem: str,
    expected_error: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    if problem == "absent-python":
        setup.grader_python.unlink()
        path = setup.grader_python
    elif problem == "non-executable-python":
        setup.grader_python.chmod(0o644)
        path = setup.grader_python
    elif problem == "absent-pyvenv-cfg":
        setup.grader_pyvenv_cfg.unlink()
        path = setup.grader_pyvenv_cfg
    elif problem == "directory-pyvenv-cfg":
        setup.grader_pyvenv_cfg.unlink()
        setup.grader_pyvenv_cfg.mkdir()
        path = setup.grader_pyvenv_cfg
    else:
        setup.grader_site_packages.rmdir()
        path = setup.grader_site_packages

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"satyrn-evals: {expected_error}: {path}\n"
    assert not setup.output.exists()


def test_host_profile_command_refuses_weights_other_than_the_pin(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    other_weights = tmp_path / "other-weights.gguf"
    other_weights.write_bytes(b"other model weights\n")

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(other_weights),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert setup.model_sha256 in captured.err
    assert not setup.output.exists()


def test_host_profile_command_refuses_a_pi_binary_with_another_version(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(
        tmp_path, host_profile, monkeypatch, pi_version="1.6.1"
    )

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "1.6.1" in captured.err
    assert "1.10.0" in captured.err
    assert not setup.output.exists()


@pytest.mark.parametrize(
    ("value", "expected_error"),
    [
        pytest.param(
            None,
            "SATYRN_DEVENV_TOOLCHAIN must name the devenv toolchain fragment",
            id="absent",
        ),
        pytest.param(
            "",
            "SATYRN_DEVENV_TOOLCHAIN must name the devenv toolchain fragment",
            id="empty",
        ),
        pytest.param(
            "relative-toolchain.json",
            "SATYRN_DEVENV_TOOLCHAIN must be an absolute path: relative-toolchain.json",
            id="relative",
        ),
    ],
)
def test_host_profile_command_requires_the_devenv_fragment_variable(
    value: str | None,
    expected_error: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    if value is None:
        monkeypatch.delenv("SATYRN_DEVENV_TOOLCHAIN")
    else:
        monkeypatch.setenv("SATYRN_DEVENV_TOOLCHAIN", value)

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"satyrn-evals: {expected_error}\n"
    assert not setup.output.exists()


@pytest.mark.parametrize(
    ("problem", "expected_error"),
    [
        pytest.param(
            "missing",
            "Cannot read the toolchain fragment {fragment}",
            id="missing",
        ),
        pytest.param(
            "malformed-json",
            "Cannot read the toolchain fragment {fragment}",
            id="malformed-json",
        ),
        pytest.param(
            "non-object",
            "toolchain fragment {fragment} must be an object",
            id="non-object",
        ),
    ],
)
def test_host_profile_command_refuses_an_unreadable_toolchain_fragment(
    problem: str,
    expected_error: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    if problem == "missing":
        setup.fragment.unlink()
    elif problem == "malformed-json":
        setup.fragment.write_text("{\n")
    else:
        setup.fragment.write_text("[]\n")

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert expected_error.format(fragment=setup.fragment) in captured.err
    assert not setup.output.exists()


def _fragment_field(data: dict[str, object], name: str) -> dict[str, object]:
    return cast("dict[str, object]", data[name])


def _set_field(name: str, value: object) -> Callable[[dict[str, object]], object]:
    def change(data: dict[str, object]) -> object:
        data[name] = value
        return None

    return change


def _pop_field(name: str) -> Callable[[dict[str, object]], object]:
    def change(data: dict[str, object]) -> object:
        return data.pop(name)

    return change


def _set_nested_field(
    parent: str, name: str, value: object
) -> Callable[[dict[str, object]], object]:
    def change(data: dict[str, object]) -> object:
        _fragment_field(data, parent)[name] = value
        return None

    return change


def _pop_nested_field(parent: str, name: str) -> Callable[[dict[str, object]], object]:
    def change(data: dict[str, object]) -> object:
        return _fragment_field(data, parent).pop(name)

    return change


@pytest.mark.parametrize(
    ("change", "expected_error"),
    [
        pytest.param(
            _set_field("schema_version", 2),
            "schema_version must be 1 for a toolchain fragment",
            id="wrong-schema-version",
        ),
        pytest.param(
            _set_field("extra", True),
            "toolchain fragment has unknown fields: extra",
            id="unknown-field",
        ),
        pytest.param(
            _pop_field("platform"),
            "toolchain fragment lacks required fields: platform",
            id="missing-field",
        ),
        pytest.param(
            _set_nested_field("revisions", "extra", "1.0.0"),
            "revisions has unknown fields: extra",
            id="unknown-revision-field",
        ),
        pytest.param(
            _pop_nested_field("revisions", "nono"),
            "revisions lacks required fields: nono",
            id="missing-revision-field",
        ),
        pytest.param(
            _set_field("schema_version", "1"),
            "schema_version must be an integer",
            id="wrong-schema-type",
        ),
        pytest.param(
            _set_field("platform", 7),
            "platform must be a non-empty string",
            id="wrong-platform-type",
        ),
        pytest.param(
            _set_field("revisions", []),
            "revisions must be an object",
            id="wrong-revisions-type",
        ),
        pytest.param(
            _set_nested_field("revisions", "pi", 7),
            "revisions.pi must be a non-empty string",
            id="wrong-revision-type",
        ),
        pytest.param(
            _set_field("toolchain_paths", []),
            "toolchain_paths must be an object",
            id="wrong-paths-type",
        ),
        pytest.param(
            _set_nested_field("toolchain_paths", "pi", "not-an-array"),
            "toolchain_paths.pi must be a non-empty array",
            id="wrong-paths-entry-type",
        ),
        pytest.param(
            _set_nested_field("toolchain_paths", "pi", [7]),
            "toolchain_paths.pi must be a non-empty string",
            id="wrong-path-type",
        ),
        pytest.param(
            _set_field("inference_executable", "relative/llama-server"),
            "inference_executable must be absolute: relative/llama-server",
            id="relative-inference-executable",
        ),
        pytest.param(
            _set_nested_field("toolchain_paths", "python", ["relative/python"]),
            "toolchain_paths.python must be absolute: relative/python",
            id="relative-toolchain-path",
        ),
    ],
)
def test_host_profile_command_refuses_an_invalid_toolchain_fragment(
    change: Callable[[dict[str, object]], object],
    expected_error: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    data = cast("dict[str, object]", json.loads(setup.fragment.read_text()))
    change(data)
    setup.fragment.write_text(json.dumps(data) + "\n")

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"satyrn-evals: {expected_error}\n"
    assert not setup.output.exists()


@pytest.mark.parametrize(
    ("target", "expected_error"),
    [
        pytest.param(
            "pi",
            "toolchain_paths.pi must be an executable file: {path}",
            id="pi",
        ),
        pytest.param(
            "inference",
            "inference_executable must be an executable file: {path}",
            id="inference",
        ),
    ],
)
def test_host_profile_command_refuses_a_non_executable_fragment_executable(
    target: str,
    expected_error: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    path = setup.pi_executable if target == "pi" else setup.inference_executable
    path.chmod(0o644)

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (f"satyrn-evals: {expected_error.format(path=path)}\n")
    assert not setup.output.exists()


@pytest.mark.parametrize("revision", ["pi", "nono", "inference"])
def test_host_profile_command_refuses_a_fragment_revision_that_differs_from_the_pin(
    revision: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(
        tmp_path,
        host_profile,
        monkeypatch,
        revision_overrides={revision: "9.9.9"},
    )

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"revisions.{revision}" in captured.err
    assert not setup.output.exists()


def test_host_profile_command_refuses_a_relative_model_path(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    monkeypatch.chdir(tmp_path)

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            "model.gguf",
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "satyrn-evals: model_path must be absolute: model.gguf\n"
    assert not setup.output.exists()


@pytest.mark.parametrize("problem", ["missing", "non-regular"])
def test_host_profile_command_refuses_a_missing_or_non_regular_model_path(
    problem: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    if problem == "missing":
        model_path = tmp_path / "missing-model.gguf"
    else:
        model_path = tmp_path / "model-directory"
        model_path.mkdir()

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(model_path),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        f"satyrn-evals: model_path must be a regular file: {model_path}\n"
    )
    assert not setup.output.exists()


def _copy_pinned_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the package pin reader at one temporary SOURCE.json copy."""
    source = tmp_path / "SOURCE.json"
    source.write_bytes(Path("src/satyrn_evals/SOURCE.json").read_bytes())
    monkeypatch.setattr("satyrn_evals.sandbox.pinned.SOURCE_PATH", source)
    return source


def test_host_profile_command_refuses_the_pinned_source_as_output(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    source = _copy_pinned_source(tmp_path, monkeypatch)
    original = source.read_bytes()

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(source),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        f"satyrn-evals: output must not replace the SOURCE.json file: {source}\n"
    )
    assert source.read_bytes() == original


def test_host_profile_command_refuses_a_symlink_output_that_aliases_the_source(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    source = _copy_pinned_source(tmp_path, monkeypatch)
    alias = tmp_path / "source-alias.json"
    alias.symlink_to(source)
    original = source.read_bytes()

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(alias),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        f"satyrn-evals: output must not replace the SOURCE.json file: {source}\n"
    )
    assert alias.is_symlink()
    assert source.read_bytes() == original


@pytest.mark.parametrize(
    ("input_name", "expected_label"),
    [
        ("model", "model_path"),
        ("fragment", "fragment"),
        ("grader_python", "grader python"),
        ("grader_pyvenv_cfg", "grader pyvenv.cfg"),
        ("inference_executable", "inference_executable"),
        ("toolchain_shell", "toolchain_paths.shell"),
    ],
)
def test_host_profile_command_refuses_an_output_that_is_an_input(
    input_name: str,
    expected_label: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    target = {
        "model": setup.model,
        "fragment": setup.fragment,
        "grader_python": setup.grader_python,
        "grader_pyvenv_cfg": setup.grader_pyvenv_cfg,
        "inference_executable": setup.inference_executable,
        "toolchain_shell": setup.toolchain_paths["shell"][0],
    }[input_name]
    original = target.read_bytes()

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(target),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        f"satyrn-evals: output must not replace the {expected_label} file: {target}\n"
    )
    assert target.read_bytes() == original


def test_host_profile_command_refuses_a_symlink_output_that_aliases_the_model(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    alias = tmp_path / "profile-alias.json"
    alias.symlink_to(setup.model)
    original = setup.model.read_bytes()

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(alias),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        f"satyrn-evals: output must not replace the model_path file: {setup.model}\n"
    )
    assert alias.is_symlink()
    assert setup.model.read_bytes() == original


@pytest.mark.parametrize(
    "existing_output",
    [True, False],
    ids=["existing-output", "new-output"],
)
def test_host_profile_command_preserves_output_on_a_write_fault(
    existing_output: bool,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    original = b"existing host profile bytes\n"
    if existing_output:
        setup.output.write_bytes(original)
    before_entries = {path.name for path in setup.output.parent.iterdir()}
    monkeypatch.setattr(
        "satyrn_evals.sandbox.host_profile.write_profile",
        _failing_write_profile,
    )

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "simulated partial write" in captured.err
    if existing_output:
        assert setup.output.read_bytes() == original
    else:
        assert not setup.output.exists()
    assert {path.name for path in setup.output.parent.iterdir()} == before_entries


def test_host_profile_command_creates_an_output_with_normal_writer_mode(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    umask_022: None,
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 0
    assert capsys.readouterr().err == ""
    assert stat.S_IMODE(setup.output.stat().st_mode) == 0o644


def test_host_profile_command_preserves_an_existing_output_mode(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    umask_022: None,
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    setup.output.write_bytes(b"existing host profile\n")
    setup.output.chmod(0o640)

    exit_code = main(
        [
            "host-profile",
            "--model-path",
            str(setup.model),
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 0
    assert capsys.readouterr().err == ""
    assert stat.S_IMODE(setup.output.stat().st_mode) == 0o640
