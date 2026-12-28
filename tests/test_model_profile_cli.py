"""Prove the model-profile command and the values it writes."""

from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.cli import main


def _profile_data(path: Path) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(path.read_text()))


def _weights(tmp_path: Path) -> Path:
    weights = tmp_path / "custom.gguf"
    weights.write_bytes(b"custom weights\n")
    return weights


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _argv(
    weights: Path,
    output: Path,
    *,
    model_id: str = "custom-model",
    context_window: str = "8192",
    extra: list[str] | None = None,
) -> list[str]:
    argv = [
        "model-profile",
        "--model-path",
        str(weights),
        "--model-id",
        model_id,
        "--context-window",
        context_window,
        "--output",
        str(output),
    ]
    return argv + (extra or [])


def test_model_profile_command_uses_documented_sampling_defaults(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    weights = _weights(tmp_path)
    output = tmp_path / "custom-defaults.json"

    exit_code = main(_argv(weights, output))

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out) == {
        "model_profile": str(output.resolve())
    }
    assert _profile_data(output)["model"] == {
        "id": "custom-model",
        "path": str(weights),
        "sha256": _digest(weights),
        "context_window": 8192,
        "max_output_tokens": 4096,
        "seed": 1,
        "temperature": 0.0,
        "top_p": 1.0,
        "top_k": 0,
        "thinking": "off",
    }


def test_model_profile_command_writes_a_complete_custom_profile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    weights = _weights(tmp_path)
    digest = _digest(weights)
    output = tmp_path / "custom.json"

    exit_code = main(
        _argv(
            weights,
            output,
            extra=[
                "--model-sha256",
                digest,
                "--max-output-tokens",
                "1024",
                "--seed",
                "7",
                "--temperature",
                "0.25",
                "--top-p",
                "0.9",
                "--top-k",
                "20",
                "--thinking",
                "high",
            ],
        )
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
        "top_k": 20,
        "thinking": "high",
    }


@pytest.mark.parametrize(
    ("model_id", "context_window", "extra", "expected_field"),
    [
        pytest.param("custom model", "8192", None, "model.id", id="model-id"),
        pytest.param("custom-model", "0", None, "context_window", id="context-window"),
        pytest.param(
            "custom-model",
            "8192",
            ["--model-sha256", "not-a-digest"],
            "expected_sha256",
            id="expected-digest",
        ),
    ],
)
def test_model_profile_command_rejects_invalid_custom_values(
    model_id: str,
    context_window: str,
    extra: list[str] | None,
    expected_field: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = _weights(tmp_path)
    output = tmp_path / "custom.json"

    exit_code = main(
        _argv(
            weights,
            output,
            model_id=model_id,
            context_window=context_window,
            extra=extra,
        )
    )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert expected_field in captured.err
    assert not output.exists()


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--seed", "-1"),
        ("--temperature", "-0.1"),
        ("--top-p", "0"),
        ("--top-k", "-1"),
    ],
)
def test_model_profile_command_rejects_invalid_sampling_values(
    flag: str,
    value: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = _weights(tmp_path)
    output = tmp_path / "custom.json"

    exit_code = main(_argv(weights, output, extra=[flag, value]))

    assert exit_code == 1
    assert capsys.readouterr().out == ""
    assert not output.exists()


def test_model_profile_command_preserves_an_existing_output_mode(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = _weights(tmp_path)
    output = tmp_path / "custom.json"
    output.write_bytes(b"old profile\n")
    output.chmod(0o640)

    exit_code = main(_argv(weights, output))

    assert exit_code == 0
    assert capsys.readouterr().err == ""
    assert stat.S_IMODE(output.stat().st_mode) == 0o640


def test_model_profile_command_rejects_output_aliases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = _weights(tmp_path)
    original_weights = weights.read_bytes()
    source = tmp_path / "SOURCE.json"
    source.write_bytes(Path("src/satyrn_evals/SOURCE.json").read_bytes())
    original_source = source.read_bytes()
    alias = tmp_path / "source-alias.json"
    alias.symlink_to(source)
    monkeypatch.setattr("satyrn_evals.sandbox.pinned.SOURCE_PATH", source)
    monkeypatch.setattr("satyrn_evals.sandbox.model_profile.SOURCE_PATH", source)

    for target in (weights, source, alias):
        exit_code = main(_argv(weights, target))

        assert exit_code == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "must not replace" in captured.err
    assert weights.read_bytes() == original_weights
    assert source.read_bytes() == original_source


def test_model_profile_command_rejects_relative_and_missing_weights_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = _weights(tmp_path)
    output = tmp_path / "custom.json"
    monkeypatch.chdir(tmp_path)
    missing = tmp_path / "missing.gguf"

    for model_path in (weights.name, missing):
        exit_code = main(
            [
                "model-profile",
                "--model-path",
                str(model_path),
                "--model-id",
                "custom-model",
                "--context-window",
                "8192",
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
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = _weights(tmp_path)
    output = tmp_path / "custom.json"
    other_digest = hashlib.sha256(b"other weights\n").hexdigest()

    exit_code = main(_argv(weights, output, extra=["--model-sha256", other_digest]))

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sha256 mismatch" in captured.err
    assert not output.exists()


def test_model_profile_command_refuses_to_overwrite_an_existing_output_on_failure(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = _weights(tmp_path)
    output = tmp_path / "custom.json"
    output.write_bytes(b"existing profile bytes\n")

    exit_code = main(_argv(weights, output, model_id="custom model"))

    assert exit_code == 1
    assert capsys.readouterr().out == ""
    assert output.read_bytes() == b"existing profile bytes\n"
    assert output.stat().st_size > 0


@pytest.mark.parametrize(
    "omitted", ["model-id", "model-path", "context-window", "output"]
)
def test_generation_requires_the_model_id_and_context_window(
    omitted: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = _weights(tmp_path)
    output = tmp_path / "custom.json"
    options = {
        "model-id": "custom-model",
        "model-path": str(weights),
        "context-window": "8192",
        "output": str(output),
    }
    argv = ["model-profile"]
    for option, value in options.items():
        if option != omitted:
            argv.extend([f"--{option}", value])

    with pytest.raises(SystemExit) as exited:
        main(argv)

    assert exited.value.code != 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert omitted in captured.err
    assert not output.exists()
