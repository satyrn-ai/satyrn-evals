"""Prove the model-profile command and its override rules."""

from __future__ import annotations

import hashlib
import json
import stat
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.cli import main
from satyrn_evals.sandbox.pinned import model_pin

MODEL_PIN_MODULE = "satyrn_evals.sandbox.model_profile.model_pin"
CLI_MODEL_PIN_MODULE = "satyrn_evals.cli.model_pin"


def _profile_data(path: Path) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(path.read_text()))


def _prepare_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path]:
    weights = tmp_path / "models" / "qwen.gguf"
    weights.parent.mkdir(parents=True)
    weights.write_bytes(b"qwen weights\n")
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    pin = replace(model_pin(), sha256=digest)
    monkeypatch.setattr(MODEL_PIN_MODULE, lambda: pin)
    monkeypatch.setattr(CLI_MODEL_PIN_MODULE, lambda: pin)
    return weights, tmp_path / "profiles" / "qwen.json"


@pytest.mark.parametrize("command", ["model-profile"])
def test_model_profile_command_writes_default_qwen(
    command: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights, output = _prepare_default(tmp_path, monkeypatch)

    exit_code = main(
        [
            command,
            "--model-path",
            str(weights),
            "--output",
            str(output),
        ]
    )

    assert exit_code == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out.strip()) == {"model_profile": str(output.resolve())}
    pin = model_pin()
    selected = replace(pin, sha256=hashlib.sha256(weights.read_bytes()).hexdigest())
    assert _profile_data(output) == {
        "schema_version": 1,
        "model": {
            "id": selected.id,
            "path": str(weights),
            "sha256": selected.sha256,
            "context_window": selected.context_window,
            "max_output_tokens": selected.max_output_tokens,
            "seed": selected.seed,
            "temperature": selected.temperature,
            "top_p": selected.top_p,
        },
    }


def test_model_profile_command_defaults_sampling_for_identity_only_override(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    weights = tmp_path / "custom.gguf"
    weights.write_bytes(b"custom weights\n")
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    output = tmp_path / "custom-defaults.json"

    exit_code = main(
        [
            "model-profile",
            "--model-path",
            str(weights),
            "--model-id",
            "custom-model",
            "--model-sha256",
            digest,
            "--context-window",
            "8192",
            "--output",
            str(output),
        ]
    )

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out) == {
        "model_profile": str(output.resolve())
    }
    assert _profile_data(output)["model"] == {
        "id": "custom-model",
        "path": str(weights),
        "sha256": digest,
        "context_window": 8192,
        "max_output_tokens": 4096,
        "seed": 1,
        "temperature": 0,
        "top_p": 1,
    }


def test_model_profile_command_writes_a_complete_custom_pin(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    weights = tmp_path / "custom.gguf"
    weights.write_bytes(b"custom weights\n")
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    output = tmp_path / "custom.json"

    exit_code = main(
        [
            "model-profile",
            "--model-path",
            str(weights),
            "--model-id",
            "custom-model",
            "--model-sha256",
            digest,
            "--context-window",
            "8192",
            "--max-output-tokens",
            "1024",
            "--seed",
            "7",
            "--temperature",
            "0.25",
            "--top-p",
            "0.9",
            "--output",
            str(output),
        ]
    )

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out) == {
        "model_profile": str(output.resolve())
    }
    assert _profile_data(output)["model"] == {
        "id": "custom-model",
        "path": str(weights),
        "sha256": digest,
        "context_window": 8192,
        "max_output_tokens": 1024,
        "seed": 7,
        "temperature": 0.25,
        "top_p": 0.9,
    }


@pytest.mark.parametrize(
    "option",
    [
        "model-id",
        "model-sha256",
        "context-window",
        "max-output-tokens",
        "seed",
        "temperature",
        "top-p",
    ],
)
def test_model_profile_command_rejects_every_incomplete_custom_override(
    option: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = tmp_path / "custom.gguf"
    weights.write_bytes(b"custom weights\n")
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    output = tmp_path / "custom.json"
    argv = ["model-profile", "--model-path", str(weights), "--output", str(output)]
    if option == "model-id":
        argv.extend(["--model-id", "custom-model"])
    elif option == "model-sha256":
        argv.extend(["--model-sha256", digest])
    elif option == "context-window":
        argv.extend(["--context-window", "8192"])
    elif option == "max-output-tokens":
        argv.extend(["--max-output-tokens", "1024"])
    elif option == "seed":
        argv.extend(["--seed", "7"])
    elif option == "temperature":
        argv.extend(["--temperature", "0.25"])
    else:
        argv.extend(["--top-p", "0.9"])

    exit_code = main(argv)

    assert exit_code == 1
    assert capsys.readouterr().out == ""
    assert not output.exists()


@pytest.mark.parametrize(
    "chosen",
    [
        ("model-id", "model-sha256"),
        ("model-id", "context-window"),
        ("model-sha256", "context-window"),
    ],
    ids=["id+sha256", "id+context", "sha256+context"],
)
def test_model_profile_command_rejects_every_two_identity_field_combination(
    chosen: tuple[str, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = tmp_path / "custom.gguf"
    weights.write_bytes(b"custom weights\n")
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    output = tmp_path / "custom.json"
    argv = ["model-profile", "--model-path", str(weights), "--output", str(output)]
    values = {
        "model-id": "custom-model",
        "model-sha256": digest,
        "context-window": "8192",
    }
    for option in chosen:
        argv.extend([f"--{option}", values[option]])

    exit_code = main(argv)

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "model overrides require" in captured.err
    assert not output.exists()


@pytest.mark.parametrize(
    ("extra_args", "expected_field"),
    [
        (
            [
                "--model-id",
                "custom-model",
                "--model-sha256",
                "0" * 64,
                "--context-window",
                "8192",
            ],
            "sha256",
        ),
        (
            [
                "--model-id",
                "custom model",
                "--model-sha256",
                "0" * 64,
                "--context-window",
                "8192",
            ],
            "model.id",
        ),
        (
            [
                "--model-id",
                "custom-model",
                "--model-sha256",
                "0" * 64,
                "--context-window",
                "0",
            ],
            "context_window",
        ),
    ],
)
def test_model_profile_command_rejects_invalid_custom_values(
    extra_args: list[str],
    expected_field: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = tmp_path / "custom.gguf"
    weights.write_bytes(b"custom weights\n")
    output = tmp_path / "custom.json"

    exit_code = main(
        [
            "model-profile",
            "--model-path",
            str(weights),
            *extra_args,
            "--output",
            str(output),
        ]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert expected_field in captured.err
    assert not output.exists()


@pytest.mark.parametrize(
    ("flag", "value"),
    [("--seed", "-1"), ("--temperature", "-0.1"), ("--top-p", "0")],
)
def test_model_profile_command_rejects_invalid_sampling_values(
    flag: str,
    value: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = tmp_path / "custom.gguf"
    weights.write_bytes(b"custom weights\n")
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    output = tmp_path / "custom.json"

    exit_code = main(
        [
            "model-profile",
            "--model-path",
            str(weights),
            "--model-id",
            "custom-model",
            "--model-sha256",
            digest,
            "--context-window",
            "8192",
            flag,
            value,
            "--output",
            str(output),
        ]
    )

    assert exit_code == 1
    assert capsys.readouterr().out == ""
    assert not output.exists()


def test_model_profile_command_preserves_an_existing_output_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights, output = _prepare_default(tmp_path, monkeypatch)
    output.parent.mkdir(parents=True)
    output.write_bytes(b"old profile\n")
    output.chmod(0o640)

    exit_code = main(
        ["model-profile", "--model-path", str(weights), "--output", str(output)]
    )

    assert exit_code == 0
    assert capsys.readouterr().err == ""
    assert stat.S_IMODE(output.stat().st_mode) == 0o640


def test_model_profile_command_rejects_output_aliases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights, output = _prepare_default(tmp_path, monkeypatch)
    source = tmp_path / "SOURCE.json"
    source.write_bytes(Path("src/satyrn_evals/SOURCE.json").read_bytes())
    original_source = source.read_bytes()
    alias = tmp_path / "source-alias.json"
    alias.symlink_to(source)
    monkeypatch.setattr("satyrn_evals.sandbox.pinned.SOURCE_PATH", source)
    monkeypatch.setattr("satyrn_evals.sandbox.model_profile.SOURCE_PATH", source)

    for target in (weights, source, alias):
        exit_code = main(
            [
                "model-profile",
                "--model-path",
                str(weights),
                "--output",
                str(target),
            ]
        )

        assert exit_code == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "must not replace" in captured.err
        assert not output.exists()
    assert weights.read_bytes() == b"qwen weights\n"
    assert source.read_bytes() == original_source


def test_model_profile_command_rejects_relative_and_missing_weights_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights, output = _prepare_default(tmp_path, monkeypatch)
    monkeypatch.chdir(tmp_path)
    missing = tmp_path / "missing.gguf"

    for model_path in ("qwen.gguf", missing):
        exit_code = main(
            [
                "model-profile",
                "--model-path",
                str(model_path),
                "--output",
                str(output),
            ]
        )

        assert exit_code == 1
        assert capsys.readouterr().out == ""
        assert not output.exists()
    assert weights.is_file()


def test_model_profile_command_rejects_weights_other_than_the_expected_digest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights, output = _prepare_default(tmp_path, monkeypatch)
    other = tmp_path / "other.gguf"
    other.write_bytes(b"other weights\n")

    exit_code = main(
        ["model-profile", "--model-path", str(other), "--output", str(output)]
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sha256 mismatch" in captured.err
    assert not output.exists()
    assert weights.is_file()


def test_model_profile_command_refuses_to_overwrite_an_existing_output_on_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights, output = _prepare_default(tmp_path, monkeypatch)
    output.parent.mkdir(parents=True)
    output.write_bytes(b"existing profile bytes\n")

    exit_code = main(
        [
            "model-profile",
            "--model-path",
            str(weights),
            "--model-id",
            "custom model",
            "--model-sha256",
            "0" * 64,
            "--context-window",
            "8192",
            "--output",
            str(output),
        ]
    )

    assert exit_code == 1
    assert capsys.readouterr().out == ""
    assert output.read_bytes() == b"existing profile bytes\n"
    assert output.stat().st_size > 0
