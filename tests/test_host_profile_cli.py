"""Prove the host-profile command: fragment checks and grader paths."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.cli import main
from satyrn_evals.runtime.verifier import verifier_environment
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.toolchain import toolchain_executable
from tests.host_profile_helpers import (
    prepare_host_profile_command as _prepare_host_profile_command,
)


def test_host_profile_command_writes_a_schema_three_profile_from_the_fragment(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)

    exit_code = main(
        [
            "host-profile",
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
    assert profile["schema_version"] == 3
    assert profile["providers"] == {"nono": {"package_revision": "0.16.0"}}
    assert profile["inference_executable"] == str(setup.inference_executable)
    assert profile["inference_package_revision"] == setup.revisions["inference"]
    assert "model_path" not in profile
    assert "model_sha256" not in profile
    assert profile["toolchain_paths"] == {
        name: [str(path) for path in paths]
        for name, paths in setup.expected_toolchain_paths().items()
    }
    assert "model_id" not in profile
    loaded = load_host_profile(setup.output)
    assert loaded.providers["nono"].package_revision == "0.16.0"
    assert loaded.inference_executable == setup.inference_executable
    assert loaded.inference_package_revision == setup.revisions["inference"]
    assert loaded.toolchain_paths == setup.expected_toolchain_paths()


def test_host_profile_command_accepts_optional_satyrn_agent_toolchain(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    work = setup.fragment.parent
    executable = work / "satyrn-agent"
    library = work / "libds4.so"
    executable.write_text("#!/bin/sh\nexit 0\n")
    executable.chmod(0o755)
    library.write_text("library\n")
    fragment = json.loads(setup.fragment.read_text())
    fragment["revisions"]["satyrn-agent"] = "0.1.0"
    fragment["toolchain_paths"]["satyrn-agent"] = [str(executable), str(library)]
    setup.fragment.write_text(json.dumps(fragment) + "\n")

    exit_code = main(["host-profile", "--output", str(setup.output)])

    assert exit_code == 0
    assert capsys.readouterr().err == ""
    profile = cast("dict[str, object]", json.loads(setup.output.read_text()))
    paths = cast("dict[str, list[str]]", profile["toolchain_paths"])
    assert paths["satyrn-agent"] == [str(executable), str(library)]
    assert load_host_profile(setup.output).toolchain_paths["satyrn-agent"] == (
        executable,
        library,
    )


def test_host_profile_command_rejects_a_wrong_satyrn_agent_revision(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    work = setup.fragment.parent
    executable = work / "satyrn-agent"
    executable.write_text("#!/bin/sh\nexit 0\n")
    executable.chmod(0o755)
    fragment = json.loads(setup.fragment.read_text())
    fragment["revisions"]["satyrn-agent"] = "9.9.9"
    fragment["toolchain_paths"]["satyrn-agent"] = [str(executable)]
    setup.fragment.write_text(json.dumps(fragment) + "\n")

    exit_code = main(["host-profile", "--output", str(setup.output)])

    assert exit_code == 1
    error = capsys.readouterr().err
    assert "revisions.satyrn-agent" in error
    assert "0.1.0" in error
    assert not setup.output.exists()


def test_host_profile_command_accepts_a_prism_inference_executable(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    prism = setup.fragment.parent / "prism-llama-server"
    prism.write_text(
        '#!/bin/sh\nprintf "version: 0.7.0-dev (build 12335, commit 2a9effa08)\\n"\n'
    )
    prism.chmod(0o755)

    exit_code = main(
        [
            "host-profile",
            "--output",
            str(setup.output),
            "--inference-executable",
            str(prism),
        ]
    )

    assert exit_code == 0
    assert capsys.readouterr().err == ""
    profile = cast("dict[str, object]", json.loads(setup.output.read_text()))
    assert profile["inference_executable"] == str(prism)
    assert profile["inference_package_revision"] == "prism-b12335-2a9effa+2a9effa08"
    toolchain_paths = cast("dict[str, list[str]]", profile["toolchain_paths"])
    assert str(prism) in toolchain_paths["llama.cpp"]
    assert str(prism.parent) in toolchain_paths["llama.cpp"]


def test_host_profile_command_rejects_a_wrong_inference_executable(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup = _prepare_host_profile_command(tmp_path, host_profile, monkeypatch)
    wrong = setup.fragment.parent / "wrong-llama-server"
    wrong.write_text("#!/bin/sh\nprintf 'wrong version\\n'\n")
    wrong.chmod(0o755)

    exit_code = main(
        [
            "host-profile",
            "--output",
            str(setup.output),
            "--inference-executable",
            str(wrong),
        ]
    )

    assert exit_code == 1
    assert (
        "inference version or source commit does not match" in capsys.readouterr().err
    )
    assert not setup.output.exists()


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
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"satyrn-evals: {expected_error}: {path}\n"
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
            "--output",
            str(setup.output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"revisions.{revision}" in captured.err
    assert not setup.output.exists()
