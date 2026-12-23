"""Prove the host-profile command: output aliases and atomic writes."""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from satyrn_evals.cli import main
from satyrn_evals.sandbox.profile import write_profile_atomically
from tests.host_profile_helpers import (
    prepare_host_profile_command as _prepare_host_profile_command,
)

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue


def _failing_write_profile(_profile: object, destination: Path) -> str:
    """Write partial bytes and raise as the injectable profile writer."""
    destination.write_bytes(b"partial host profile bytes\n")
    raise OSError("simulated partial write")


def _write_with_failing_profile(profile: dict[str, JsonValue], output: Path) -> None:
    """Write a profile through the failing injectable writer."""
    write_profile_atomically(profile, output, write=_failing_write_profile)


@pytest.fixture
def umask_022() -> Iterator[None]:
    previous = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(previous)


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
        "satyrn_evals.sandbox.host_profile.write_profile_atomically",
        _write_with_failing_profile,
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
