"""Prove that an attempt is prepared from a loaded case below one run root."""

from __future__ import annotations

from pathlib import Path

from satyrn_evals.cases.loader import LoadedCase
from satyrn_evals.runtime.attempt import prepare_attempt
from satyrn_evals.runtime.config import EngineConfig
from tests.attempt_helpers import fixture_model_profile
from tests.cases.conftest import INSTRUCTION

GRADER_MARKER: str = "grader-only-marker"


def _config(root: Path) -> EngineConfig:
    return EngineConfig(
        sandbox_provider="nono",
        host_profile_path=root / "host.json",
        run_root=root / "run",
        model_profile=fixture_model_profile(root),
    )


def test_attempt_uses_the_case_id_and_hash(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = prepare_attempt("pydantic-evals", _config(tmp_path), loaded_case)

    assert attempt.case is loaded_case
    assert attempt.case.spec.id == "alpha"
    assert attempt.case.sha256 == loaded_case.sha256


def test_attempt_writes_artifacts_below_the_run_root(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    config = _config(tmp_path)

    attempt = prepare_attempt("pydantic-evals", config, loaded_case)

    assert attempt.run_id.startswith("pydantic-evals-")
    assert attempt.workspace == config.run_root / "workspaces" / attempt.run_id
    assert attempt.artifacts == config.run_root / "runs" / attempt.run_id
    assert attempt.workspace.is_relative_to(config.run_root)
    assert attempt.artifacts.is_relative_to(config.run_root)
    for name in ("instruction.md", "pristine.json", "agent-config.json"):
        assert (attempt.artifacts / name).is_file()


def test_attempt_copies_the_authored_workspace_without_the_grader(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    canary = loaded_case.root / "grader" / "canary"
    canary.write_text(GRADER_MARKER)
    authored = loaded_case.workspace / "specs" / "mission.md"

    attempt = prepare_attempt("pydantic-evals", _config(tmp_path), loaded_case)

    assert (attempt.workspace / "specs" / "mission.md").is_file()
    assert not (attempt.workspace / "grader").exists()
    assert not (attempt.workspace / "baseline").exists()
    for path in attempt.workspace.rglob("*"):
        if path.is_file():
            assert GRADER_MARKER not in path.read_text(errors="replace")
    (attempt.workspace / "agent-work.txt").write_text("written by the agent")
    assert not (loaded_case.workspace / "agent-work.txt").exists()
    assert authored.read_text() == "The alpha mission.\n"


def test_attempt_writes_the_loader_instruction_with_one_trailing_newline(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = prepare_attempt("pydantic-evals", _config(tmp_path), loaded_case)

    written = (attempt.artifacts / "instruction.md").read_text()

    assert written == INSTRUCTION.strip() + "\n"
    assert written == loaded_case.instruction + "\n"
    assert not written.endswith("\n\n")
