"""Prove the acceptance declaration survives loading, hashing, and commands."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.model import AcceptanceInputs, content_hash
from satyrn_evals.runtime.attempt import prepare_attempt
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.sandbox.agent import SATYRN_AGENT, AgentInputs, agent_for_model
from tests.attempt_helpers import fixture_model_profile
from tests.cases.conftest import TemporaryCase, write_case
from tests.model_profile_helpers import model_settings

CHECK_RELATIVE = "acceptance/test_acceptance.py"
CHECK_TEXT = "def test_ok():\n    assert True\n"


def _case_with_acceptance(
    root: Path,
    *,
    file: str = CHECK_RELATIVE,
    command: tuple[str, ...] = ("{python}", "-m", "pytest", CHECK_RELATIVE),
) -> tuple[TemporaryCase, Path, str]:
    temporary = write_case(root)
    workspace = temporary.case_dir / "workspace"
    check = workspace / CHECK_RELATIVE
    check.parent.mkdir(parents=True, exist_ok=True)
    check.write_text(CHECK_TEXT, encoding="utf-8")
    declaration = (
        "  acceptance:\n"
        f"    file: {file}\n"
        "    command: [" + ", ".join(json.dumps(token) for token in command) + "]\n"
    )
    case_file = temporary.case_dir / "case.yaml"
    original = case_file.read_text()
    case_file.write_text(
        original.replace(
            "  instruction: instruction.md\n  workspace: workspace\n",
            "  instruction: instruction.md\n  workspace: workspace\n" + declaration,
        )
    )
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )
    return TemporaryCase(temporary.root, entry, temporary.case_dir), check, entry.sha256


def _with_declaration(
    temporary: TemporaryCase,
    *,
    file: str = CHECK_RELATIVE,
    command: tuple[str, ...] = ("{python}", "-m", "pytest", CHECK_RELATIVE),
) -> TemporaryCase:
    declaration = (
        "  acceptance:\n"
        f"    file: {file}\n"
        "    command: [" + ", ".join(json.dumps(token) for token in command) + "]\n"
    )
    case_file = temporary.case_dir / "case.yaml"
    original = case_file.read_text()
    case_file.write_text(
        original.replace(
            "  instruction: instruction.md\n  workspace: workspace\n",
            "  instruction: instruction.md\n  workspace: workspace\n" + declaration,
        )
    )
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )
    return TemporaryCase(temporary.root, entry, temporary.case_dir)


def test_loader_keeps_acceptance_declaration_and_digest(tmp_path: Path) -> None:
    temporary, check, _ = _case_with_acceptance(tmp_path / "repo")
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )

    case = load_case(entry, temporary.root)

    assert case.acceptance_file == CHECK_RELATIVE
    assert case.acceptance_command == ("{python}", "-m", "pytest", CHECK_RELATIVE)
    assert case.acceptance_sha256 == hashlib.sha256(check.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    ("file", "message"),
    [
        ("acceptance/missing.py", "not a file"),
        ("../outside.py", "validation error|leaves the case|below the case"),
    ],
)
def test_loader_rejects_a_missing_or_outside_acceptance_file(
    tmp_path: Path, file: str, message: str
) -> None:
    temporary = write_case(tmp_path / "repo")
    temporary = _with_declaration(temporary, file=file)

    with pytest.raises(Exception, match=message):
        load_case(temporary.entry, temporary.root)


def test_acceptance_inputs_reject_invalid_commands() -> None:
    with pytest.raises(ValidationError):
        AcceptanceInputs.model_validate({"file": CHECK_RELATIVE, "command": []})
    with pytest.raises(ValidationError, match=r"\{python\}"):
        AcceptanceInputs.model_validate(
            {"file": CHECK_RELATIVE, "command": ["python", "-m", "pytest"]}
        )


def test_acceptance_file_change_changes_case_hash_and_inputs_digest(
    tmp_path: Path,
) -> None:
    first, _check, first_hash = _case_with_acceptance(tmp_path / "one")
    second, second_check, _ = _case_with_acceptance(tmp_path / "two")
    original_two_hash = content_hash(second.case_dir)
    second_check.write_text(CHECK_TEXT + "\n# changed\n", encoding="utf-8")
    changed_hash = content_hash(second.case_dir)
    assert changed_hash != original_two_hash

    first_case = load_case(first.entry, first.root)
    second_case = load_case(
        second.entry.model_copy(update={"sha256": changed_hash}), second.root
    )
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )
    first_attempt = prepare_attempt(
        "pydantic-evals", config, first_case, agent=SATYRN_AGENT
    )
    second_attempt = prepare_attempt(
        "pydantic-evals", config, second_case, agent=SATYRN_AGENT
    )
    document = json.loads((first_attempt.artifacts / "agent-config.json").read_text())
    assert document["inputs"]["acceptance"] == {
        CHECK_RELATIVE: first_case.acceptance_sha256
    }
    assert first_attempt.inputs_sha256 != second_attempt.inputs_sha256
    assert first_hash != changed_hash


def test_satyrn_agent_receives_case_acceptance_declaration_flags() -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    inputs = AgentInputs(
        acceptance_file=CHECK_RELATIVE,
        acceptance_sha256="a" * 64,
        acceptance_command=("{python}", "-m", "pytest", CHECK_RELATIVE),
    )
    executable = Path("/toolchain/satyrn-agent")
    plain = selected.commands_for(executable, ("fix",), Path("state"))[0]
    declared = selected.commands_for(
        executable, ("fix",), Path("state"), inputs=inputs
    )[0]
    sequence = selected.commands_for(
        executable, ("first", "second"), Path("state"), inputs=inputs
    )[0]

    assert "--acceptance-file" not in plain
    assert declared[declared.index("--acceptance-file") + 1] == CHECK_RELATIVE
    assert declared[declared.index("--acceptance-sha256") + 1] == "a" * 64
    assert "--acceptance-command={python}" in declared
    assert "--acceptance-command=-m" in declared
    assert "--acceptance-command={python}" in sequence
    assert selected.digest(inputs=inputs) != selected.digest()
