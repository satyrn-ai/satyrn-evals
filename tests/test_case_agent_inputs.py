"""Prove declared case agent inputs reach commands and trial artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.model import CaseSpec, content_hash
from satyrn_evals.runtime.attempt import prepare_attempt
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.sandbox.agent import (
    PI_AGENT,
    SATYRN_AGENT,
    SUBSTITUTE_AGENT,
    AgentInputs,
    agent_for_model,
)
from tests.attempt_helpers import fixture_model_profile
from tests.cases.conftest import TemporaryCase, write_case
from tests.model_profile_helpers import model_settings


def _case_with_inputs(
    tmp_path: Path,
    *,
    extensions: tuple[str, ...] = (),
    skills: tuple[str, ...] = (),
) -> tuple[TemporaryCase, Path]:
    temporary = write_case(tmp_path / "repo")
    workspace = temporary.case_dir / "workspace"
    for relative in extensions:
        path = workspace / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# extension\n")
    for relative in skills:
        path = workspace / relative
        path.mkdir(parents=True, exist_ok=True)
        (path / "SKILL.md").write_text("# skill\n")
    lines = ["  instruction: instruction.md", "  workspace: workspace"]
    if extensions:
        lines.append("  extensions: [" + ", ".join(extensions) + "]")
    if skills:
        lines.append("  skills: [" + ", ".join(skills) + "]")
    original = (temporary.case_dir / "case.yaml").read_text()
    original = original.replace(
        "  instruction: instruction.md\n  workspace: workspace\n",
        "\n".join(lines) + "\n",
    )
    (temporary.case_dir / "case.yaml").write_text(original)
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )
    return TemporaryCase(temporary.root, entry, temporary.case_dir), workspace


def test_case_schema_accepts_extensions_and_skills() -> None:
    spec = CaseSpec.model_validate(
        {
            "id": "alpha",
            "title": "Alpha",
            "inputs": {
                "instruction": "instruction.md",
                "workspace": "workspace",
                "extensions": ["extensions/guard.py"],
                "skills": ["skills/alpha"],
            },
            "interface": {
                "command": ["{python}", "-m", "uvicorn", "app:app", "--port", "{port}"]
            },
            "sandbox": {
                "hardware": "local-gpu",
                "network": "loopback-only",
                "artifacts": ["workspace"],
                "toolchains": ["pi"],
            },
            "expected_output": {
                "checks": ["grader_tests/test_home.py::test_home"],
                "known_broken_check": "grader_tests/test_home.py::test_home",
            },
            "metadata": {"tags": ["web"], "source": "provenance.json"},
        }
    )

    assert spec.inputs.extensions == ("extensions/guard.py",)
    assert spec.inputs.skills == ("skills/alpha",)


def test_loader_validates_and_keeps_declared_inputs(tmp_path: Path) -> None:
    temporary, _ = _case_with_inputs(
        tmp_path,
        extensions=("extensions/guard.py",),
        skills=("skills/alpha",),
    )

    case = load_case(temporary.entry, temporary.root)

    assert case.extensions == ("extensions/guard.py",)
    assert case.skills == ("skills/alpha",)


@pytest.mark.parametrize(
    ("extensions", "skills", "message"),
    [
        (("missing.py",), (), "Extension path is not a file"),
        ((), ("missing-dir",), "Skill path is not a directory"),
    ],
)
def test_loader_rejects_missing_or_wrong_type_inputs(
    tmp_path: Path,
    extensions: tuple[str, ...],
    skills: tuple[str, ...],
    message: str,
) -> None:
    temporary, _ = _case_with_inputs(tmp_path)
    lines = ["  instruction: instruction.md", "  workspace: workspace"]
    if extensions:
        lines.append("  extensions: [" + ", ".join(extensions) + "]")
    if skills:
        lines.append("  skills: [" + ", ".join(skills) + "]")
    original = (temporary.case_dir / "case.yaml").read_text()
    (temporary.case_dir / "case.yaml").write_text(
        original.replace(
            "  instruction: instruction.md\n  workspace: workspace\n",
            "\n".join(lines) + "\n",
        )
    )
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )

    with pytest.raises(ValueError, match=message):
        load_case(entry, temporary.root)


def test_loader_rejects_an_input_symlink_outside_workspace(tmp_path: Path) -> None:
    temporary, workspace = _case_with_inputs(tmp_path, extensions=("link.py",))
    outside = tmp_path / "outside.py"
    outside.write_text("# outside\n")
    (workspace / "link.py").unlink()
    (workspace / "link.py").symlink_to(outside)
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )

    with pytest.raises(ValueError, match="leaves the case"):
        load_case(entry, temporary.root)


def test_pi_command_loads_declared_extensions_and_skills(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings())
    executable = Path("/toolchain/pi")
    inputs = AgentInputs(
        extensions=("extensions/guard.py",),
        skills=("skills/alpha",),
    )

    single = selected.commands_for(executable, ("fix",), tmp_path, inputs=inputs)
    sequence = selected.commands_for(
        executable, ("first", "second"), tmp_path / "state", inputs=inputs
    )

    assert single[0].count("--extension") == 1
    assert single[0][single[0].index("--extension") + 1] == "extensions/guard.py"
    assert single[0][single[0].index("--skill") + 1] == "skills/alpha"
    assert "--no-extensions" in single[0]
    assert "--no-skills" in single[0]
    assert all("--extension" in command for command in sequence)
    assert selected.digest(inputs=inputs) != selected.digest()


def test_satyrn_agent_command_applies_policy_and_inputs(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    executable = Path("/toolchain/satyrn-agent")
    inputs = AgentInputs(
        extensions=("extensions/guard.py",),
        skills=("skills/alpha",),
    )

    base = selected.commands_for(executable, ("fix",), tmp_path)[0]
    single = selected.commands_for(executable, ("fix",), tmp_path, inputs=inputs)[0]
    sequence = selected.commands_for(
        executable, ("first", "second"), tmp_path / "state", inputs=inputs
    )[0]

    assert "--no-context-files" in base
    assert "--no-skills" in base
    assert "--no-context-files" in single
    assert "--no-skills" in single
    assert single[single.index("--skill") + 1] == "skills/alpha"
    assert single[single.index("--extension") + 1] == "extensions/guard.py"
    assert "--no-context-files" in sequence
    assert "--extension" in sequence
    assert selected.digest(inputs=inputs) != selected.digest()


def test_agents_without_input_support_reject_declared_inputs(tmp_path: Path) -> None:
    inputs = AgentInputs(extensions=("extensions/guard.py",))

    with pytest.raises(ValueError, match="does not support extensions or skills"):
        SUBSTITUTE_AGENT.commands_for(
            Path("/toolchain/python"), ("fix",), tmp_path, inputs=inputs
        )
    with pytest.raises(ValueError, match="does not support extensions or skills"):
        SUBSTITUTE_AGENT.digest(inputs=inputs)


def test_prepare_attempt_records_input_paths_hashes_and_digest(tmp_path: Path) -> None:
    temporary, _ = _case_with_inputs(
        tmp_path,
        extensions=("extensions/guard.py",),
        skills=("skills/alpha",),
    )
    case = load_case(temporary.entry, temporary.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )

    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)

    document = json.loads((attempt.artifacts / "agent-config.json").read_text())
    assert document["inputs"]["extensions"] == {
        "extensions/guard.py": hashlib.sha256(b"# extension\n").hexdigest()
    }
    skill_digest = hashlib.sha256()
    skill_digest.update(b"SKILL.md\0")
    skill_digest.update(b"# skill\n")
    assert document["inputs"]["skills"] == {"skills/alpha": skill_digest.hexdigest()}
    assert document["command_sha256"] == attempt.agent.digest(
        inputs=AgentInputs(
            extensions=("extensions/guard.py",), skills=("skills/alpha",)
        ),
        input_digests=document["inputs"],
        extra_arguments=(
            "--model",
            "<model-profile>",
            "--ctx",
            str(attempt.config.model_profile.settings.context_window),
        ),
    )
    assert document["inputs_sha256"] == attempt.inputs_sha256


def test_default_inputs_keep_agent_config_shape(tmp_path: Path) -> None:
    temporary = write_case(tmp_path / "repo")
    case = load_case(temporary.entry, temporary.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=PI_AGENT)
    document = json.loads((attempt.artifacts / "agent-config.json").read_text())

    assert document["inputs"] == {"extensions": {}, "skills": {}}


def test_system_prefix_is_loaded_and_passed_to_agents(tmp_path: Path) -> None:
    temporary = write_case(tmp_path / "repo")
    prefix = temporary.case_dir / "workspace" / "prefix.txt"
    prefix.write_text("ROLE SENTENCE.\n")
    original = (temporary.case_dir / "case.yaml").read_text()
    (temporary.case_dir / "case.yaml").write_text(
        original.replace(
            "  workspace: workspace\n",
            "  workspace: workspace\n  system_prefix: prefix.txt\n",
        )
    )
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )

    case = load_case(entry, temporary.root)

    assert case.system_prefix == "ROLE SENTENCE."
    inputs = AgentInputs(system_prefix=case.system_prefix)
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    command = selected.commands_for(
        Path("/toolchain/satyrn-agent"), ("fix",), tmp_path, inputs=inputs
    )[0]
    assert command[command.index("--system-prefix") + 1] == "ROLE SENTENCE."
    assert selected.digest(inputs=inputs) != selected.digest()
    pi_command = agent_for_model(model_settings()).commands_for(
        Path("/toolchain/pi"), ("fix",), tmp_path, inputs=inputs
    )[0]
    assert (
        pi_command[pi_command.index("--append-system-prompt") + 1] == "ROLE SENTENCE."
    )


def test_prepare_attempt_hashes_system_prefix(tmp_path: Path) -> None:
    temporary = write_case(tmp_path / "repo")
    prefix = temporary.case_dir / "workspace" / "prefix.txt"
    prefix.write_text("ROLE SENTENCE.\n")
    original = (temporary.case_dir / "case.yaml").read_text()
    (temporary.case_dir / "case.yaml").write_text(
        original.replace(
            "  workspace: workspace\n",
            "  workspace: workspace\n  system_prefix: prefix.txt\n",
        )
    )
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )
    case = load_case(entry, temporary.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )

    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)

    document = json.loads((attempt.artifacts / "agent-config.json").read_text())
    assert document["inputs"]["system_prefix"] == {
        "sha256": hashlib.sha256(b"ROLE SENTENCE.").hexdigest()
    }
