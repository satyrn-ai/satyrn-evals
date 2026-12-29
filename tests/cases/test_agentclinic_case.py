"""Prove that the real AgentClinic case loads and proves without a model."""

from __future__ import annotations

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.model import InstructionInputs
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.json import read_json
from tests.cases.agentclinic_helpers import (
    APPROVER,
    CASE_ID,
    EXPECTED_CHECKS,
    LANGUAGE_CHECK,
    LAYOUT,
    PROMPT,
    PROVENANCE,
    REPOSITORY_ROOT,
    expected_instruction,
    loaded,
    tree_contents,
    workspace_text,
)
from tests.support import as_array, text


def test_the_agentclinic_case_loads_without_a_model() -> None:
    """The real case files load through the registry and the loader."""
    registry = Registry.load(REPOSITORY_ROOT)
    entry = registry.entry(CASE_ID)
    case = load_case(entry, REPOSITORY_ROOT)
    assert CASE_ID in registry.approved()
    assert entry.approved_by == APPROVER
    assert case.sha256 == entry.sha256
    assert case.root == (REPOSITORY_ROOT / "cases" / CASE_ID).resolve()
    assert case.spec.id == CASE_ID
    assert case.spec.title == "The home page renders with an HTML5 document"
    assert isinstance(case.spec.inputs, InstructionInputs)
    assert case.spec.inputs.instruction == "instruction.md"
    assert case.spec.inputs.workspace == "workspace"
    assert case.spec.metadata.tags == ("web", "templating")
    assert case.spec.metadata.source == "provenance.json"
    assert case.spec.sandbox.hardware == "local-gpu"
    assert case.spec.sandbox.network == "loopback-only"
    assert case.spec.sandbox.artifacts == ("workspace",)
    assert case.spec.sandbox.toolchains == ("pi", "python", "llama.cpp")
    assert case.layout == LAYOUT
    assert case.provenance == PROVENANCE
    expected = as_array(read_json(case.grader / "expected.json"))
    assert tuple(text(node) for node in expected) == EXPECTED_CHECKS
    assert case.expected_checks == EXPECTED_CHECKS
    assert case.known_broken_check == LANGUAGE_CHECK
    assert case.instruction == expected_instruction(case)
    assert case.instruction.count("# Mission") == 1
    assert case.instruction.count("# AgentClinic roadmap") == 1
    assert case.instruction.count("# Tech Stack") == 1
    assert case.instruction.count(PROMPT) == 1
    assert (
        case.instruction.index("# Mission")
        < case.instruction.index("# AgentClinic roadmap")
        < case.instruction.index("# Tech Stack")
        < case.instruction.index(PROMPT)
    )


def test_the_workspace_holds_no_grader_and_a_canary_is_present() -> None:
    """The hidden grader stays out of the workspace, and the canary exists."""
    case = loaded()
    assert (case.workspace / "pyproject.toml").is_file()
    assert (case.workspace / "specs" / "mission.md").is_file()
    for hidden in ("expected.json", "grader", "grader_tests", "canary"):
        assert not (case.workspace / hidden).exists()
    assert case.grader != case.workspace
    assert (case.grader / "test_phase1_home.py").is_file()
    assert (case.grader / "_contract.py").is_file()
    canary = case.grader / "canary"
    assert canary.is_file()
    assert not canary.is_symlink()
    assert canary.stat().st_size > 0
    token = canary.read_text().strip()
    assert len(token) > 0
    assert token not in workspace_text(case.workspace)


def test_the_real_baselines_differ_only_by_the_language_attribute() -> None:
    """The real known-broken tree removes one attribute from one file."""
    case = loaded()
    known_good = tree_contents(case.known_good)
    known_broken = tree_contents(case.known_broken)
    assert known_good.keys() == known_broken.keys()
    changed = [
        name for name in sorted(known_good) if known_good[name] != known_broken[name]
    ]
    assert changed == ["templates/base.html"]
    language = b'<html lang="en">'
    assert language in known_good["templates/base.html"]
    restored = known_broken["templates/base.html"].replace(b"<html>", language, 1)
    assert restored == known_good["templates/base.html"]
