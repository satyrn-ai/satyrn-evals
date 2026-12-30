"""Prove ordered acceptance steps load, validate, hash, and reach attempts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.model import AcceptanceInputs, PromptsInputs, content_hash
from satyrn_evals.runtime.attempt import prepare_attempt
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.sandbox.agent import SATYRN_AGENT
from tests.attempt_helpers import fixture_model_profile
from tests.cases.conftest import TemporaryCase, write_case

PROMPTS: tuple[str, ...] = ("First prompt.", "Second prompt.")
STEP_FILES: tuple[str, str] = (
    "acceptance/feature1_acceptance.py",
    "acceptance/feature2_acceptance.py",
)


def _approve(temporary: TemporaryCase) -> TemporaryCase:
    sha256 = content_hash(temporary.case_dir)
    entry = temporary.entry.model_copy(update={"sha256": sha256})
    (temporary.root / "cases" / "manifest.json").write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": entry.id,
                        "sha256": entry.sha256,
                        "approved_by": entry.approved_by,
                    }
                ]
            }
        )
        + "\n"
    )
    return TemporaryCase(temporary.root, entry, temporary.case_dir)


def _declaration(steps: list[tuple[str, str]]) -> str:
    lines = ["  acceptance_steps:"]
    for file, command_file in steps:
        lines.append(f"    - file: {file}")
        lines.append(
            "      command: ["
            + ", ".join(
                json.dumps(token)
                for token in ("{python}", "-m", "pytest", "-q", command_file)
            )
            + "]"
        )
    return "\n".join(lines) + "\n"


def _case_with_steps(
    root: Path,
    *,
    prompts: tuple[str, ...] = PROMPTS,
    steps: tuple[tuple[str, str], ...] | None = None,
    extra_declaration: str = "",
) -> TemporaryCase:
    temporary = write_case(root)
    case_dir = temporary.case_dir
    (case_dir / "instruction.md").unlink()
    prompt_dir = case_dir / "prompts"
    prompt_dir.mkdir()
    for index, prompt in enumerate(prompts, start=1):
        (prompt_dir / f"{index:02d}.md").write_text(prompt + "\n")
    workspace = case_dir / "workspace"
    selected = (
        tuple((file, file) for file in STEP_FILES) if steps is None else steps
    )
    for file, _command_file in selected:
        path = workspace / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {file}\ndef test_ok():\n    assert True\n")
    case_file = case_dir / "case.yaml"
    original = case_file.read_text()
    declaration = _declaration(list(selected))
    if extra_declaration:
        declaration = extra_declaration + declaration
    case_file.write_text(
        original.replace(
            "  instruction: instruction.md\n  workspace: workspace\n",
            "  prompts: prompts\n  workspace: workspace\n" + declaration,
        )
    )
    return _approve(temporary)


def _sequence_inputs(
    *,
    steps: list[dict[str, list[str] | str]] | None = None,
    acceptance: dict[str, list[str] | str] | None = None,
) -> PromptsInputs:
    data: dict[str, object] = {"prompts": "prompts", "workspace": "workspace"}
    if steps is not None:
        data["acceptance_steps"] = steps
    if acceptance is not None:
        data["acceptance"] = acceptance
    return PromptsInputs.model_validate(data)


def test_loader_reads_ordered_acceptance_steps_with_digests(tmp_path: Path) -> None:
    temporary = _case_with_steps(tmp_path / "repo")

    case = load_case(temporary.entry, temporary.root)

    assert isinstance(case.spec.inputs, PromptsInputs)
    assert case.acceptance_file is None
    assert case.acceptance_sha256 is None
    assert [step.file for step in case.acceptance_steps] == list(STEP_FILES)
    for step in case.acceptance_steps:
        path = case.workspace / step.file
        assert step.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
        assert step.command == (
            "{python}",
            "-m",
            "pytest",
            "-q",
            step.file,
        )


def test_loader_refuses_acceptance_step_count_that_differs_from_prompts(
    tmp_path: Path,
) -> None:
    temporary = _case_with_steps(
        tmp_path / "repo",
        steps=(("acceptance/feature1_acceptance.py", "acceptance/feature1_acceptance.py"),),
    )

    with pytest.raises(ValueError, match="one step per prompt"):
        load_case(temporary.entry, temporary.root)


def test_loader_refuses_a_missing_acceptance_step_file(tmp_path: Path) -> None:
    temporary = _case_with_steps(tmp_path / "repo")
    (temporary.case_dir / "workspace" / STEP_FILES[0]).unlink()
    temporary = _approve(temporary)

    with pytest.raises(ValueError, match="not a file"):
        load_case(temporary.entry, temporary.root)


def test_prompts_inputs_refuse_escaping_and_duplicate_step_files() -> None:
    escaping = [{"file": "../outside.py", "command": ["{python}", "-c", "pass"]}]
    with pytest.raises(ValidationError):
        _sequence_inputs(steps=escaping)
    duplicate = [
        {"file": STEP_FILES[0], "command": ["{python}", "-c", "pass"]},
        {"file": STEP_FILES[0], "command": ["{python}", "-c", "pass"]},
    ]
    with pytest.raises(ValidationError, match="distinct"):
        _sequence_inputs(steps=duplicate)


def test_prompts_inputs_refuse_both_acceptance_forms() -> None:
    declaration: dict[str, list[str] | str] = {
        "file": STEP_FILES[0],
        "command": ["{python}", "-c", "pass"],
    }
    with pytest.raises(ValidationError, match="both acceptance and acceptance_steps"):
        _sequence_inputs(steps=[declaration, declaration], acceptance=declaration)


def test_acceptance_steps_refuse_an_empty_list_and_missing_python() -> None:
    with pytest.raises(ValidationError, match="must not be empty"):
        _sequence_inputs(steps=[])
    with pytest.raises(ValidationError, match=r"\{python\}"):
        _sequence_inputs(
            steps=[
                {"file": STEP_FILES[0], "command": ["python", "-c", "pass"]},
                {"file": STEP_FILES[1], "command": ["{python}", "-c", "pass"]},
            ]
        )


def test_acceptance_step_change_changes_case_hash_and_input_digests(
    tmp_path: Path,
) -> None:
    original = _case_with_steps(tmp_path / "one")
    original_case = load_case(original.entry, original.root)
    changed = _case_with_steps(tmp_path / "two")
    (changed.case_dir / "workspace" / STEP_FILES[0]).write_text(
        "# changed\ndef test_ok():\n    assert True\n"
    )
    changed_hash = content_hash(changed.case_dir)
    assert changed_hash != original.entry.sha256
    changed_case = load_case(
        changed.entry.model_copy(update={"sha256": changed_hash}), changed.root
    )

    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )
    attempt = prepare_attempt("pydantic-evals", config, changed_case, agent=SATYRN_AGENT)
    original_attempt = prepare_attempt(
        "pydantic-evals", config, original_case, agent=SATYRN_AGENT
    )
    document = json.loads((attempt.artifacts / "agent-config.json").read_text())

    step_digests = {step.file: step.sha256 for step in changed_case.acceptance_steps}
    assert document["inputs"]["acceptance_steps"] == step_digests
    manifest_relative = document["acceptance_manifest"]
    manifest_path = attempt.artifacts / manifest_relative
    assert manifest_path.is_file()
    assert not manifest_path.is_relative_to(attempt.workspace)
    manifest_sha256 = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    assert manifest_sha256 == document["acceptance_manifest_sha256"]
    assert document["inputs"]["acceptance_manifest"] == {"sha256": manifest_sha256}
    manifest = json.loads(manifest_path.read_text())
    assert [step["file"] for step in manifest["steps"]] == list(STEP_FILES)
    assert [step["sha256"] for step in manifest["steps"]] == [
        step_digests[file] for file in STEP_FILES
    ]
    assert attempt.inputs_sha256 != original_attempt.inputs_sha256

    reordered = _case_with_steps(
        tmp_path / "three",
        steps=(
            (STEP_FILES[1], STEP_FILES[1]),
            (STEP_FILES[0], STEP_FILES[0]),
        ),
    )
    reordered_case = load_case(reordered.entry, reordered.root)
    reordered_attempt = prepare_attempt(
        "pydantic-evals", config, reordered_case, agent=SATYRN_AGENT
    )
    assert reordered_attempt.inputs_sha256 != original_attempt.inputs_sha256


def test_acceptance_inputs_reject_invalid_commands() -> None:
    with pytest.raises(ValidationError):
        AcceptanceInputs.model_validate(
            {"file": STEP_FILES[0], "command": []}
        )
