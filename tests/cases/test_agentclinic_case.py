"""Prove that the real AgentClinic case loads and proves without a model."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from satyrn_evals.cases.fixture import prove
from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import Provenance, Redaction
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.grade import Layout
from satyrn_evals.runtime.json import read_json
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.provider import create_provider
from tests.support import as_array, text

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-01-home-page"
APPROVER: str = "rochecompaan"
EXPECTED_CHECKS: tuple[str, ...] = (
    "grader_tests/test_phase1_home.py::test_home_has_html5_doctype",
    "grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language",
    "grader_tests/test_phase1_home.py::test_home_still_returns_200_and_tagline",
    "grader_tests/test_phase1_home.py::test_home_still_has_navigation_links",
)
LANGUAGE_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language"
)
LAYOUT: Layout = Layout(
    allow=("app.py", "templates/**", "tests/**", "specs/**"),
    ignore=(
        ".venv/**",
        "__pycache__/**",
        "*.pyc",
        "*.log",
        "*.db",
        ".git/**",
        ".pytest_cache/**",
        "grader_tests/**",
    ),
)
PROVENANCE: Provenance = Provenance(
    source="https://github.com/andrevanzuydam/mellum-worker",
    commit="f6e5f48a706b8e98e74d82e526c1934f022e169a",
    license="MIT",
    author="rochecompaan",
    reviewer="rochecompaan",
    redaction=Redaction(
        patterns=("credential", "home-path", "email", "ip-address"),
        applied_at="2026-12-14T23:58:24Z",
    ),
)
PROMPT: str = (
    "Implement Phase 1 — Home Page.\n"
    "\n"
    "Work only inside the project directory. The sandbox refuses every other path,\n"
    "so do not read or list files outside it, and do not try to find the host\n"
    "layout."
)
SPEC_PARTS: tuple[str, ...] = ("mission.md", "roadmap.md", "tech-stack.md")
HOST_PROFILE: str | None = os.environ.get("SATYRN_HOST_PROFILE") or None


def _loaded() -> LoadedCase:
    """Load the approved real case through the registry."""
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(CASE_ID), REPOSITORY_ROOT)


def _expected_instruction(case: LoadedCase) -> str:
    """Join the three specs and the prompt in the authored order."""
    specs = case.workspace / "specs"
    parts: list[str] = [(specs / name).read_text().strip() for name in SPEC_PARTS]
    parts.append(PROMPT)
    return "\n\n".join(parts)


def _workspace_text(workspace: Path) -> str:
    """Return every workspace file as one text value."""
    return "\n".join(
        path.read_text(errors="replace")
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    )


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
    assert case.spec.inputs.instruction == "instruction.md"
    assert case.spec.inputs.workspace == "workspace"
    assert case.spec.metadata.tags == ("web", "templating")
    assert case.spec.metadata.source == "provenance.json"
    assert case.spec.metadata.model == "satyrn-local/qwen3.8-27b"
    assert case.spec.sandbox.hardware == "local-qwen"
    assert case.spec.sandbox.network == "loopback-only"
    assert case.spec.sandbox.artifacts == ("workspace",)
    assert case.spec.sandbox.toolchains == ("pi", "python", "llama.cpp")
    assert case.layout == LAYOUT
    assert case.provenance == PROVENANCE

    expected = as_array(read_json(case.grader / "expected.json"))
    assert tuple(text(node) for node in expected) == EXPECTED_CHECKS
    assert case.expected_checks == EXPECTED_CHECKS

    assert case.instruction == _expected_instruction(case)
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
    case = _loaded()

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
    assert token not in _workspace_text(case.workspace)


@pytest.mark.skipif(
    HOST_PROFILE is None,
    reason="SATYRN_HOST_PROFILE is absent, so the sandbox proof cannot start",
)
def test_the_agentclinic_case_proves_in_the_sandbox() -> None:
    """Prove both baselines with the real provider on a qualified host."""
    profile_path = os.environ.get("SATYRN_HOST_PROFILE")
    assert profile_path is not None
    host = load_host_profile(Path(profile_path))
    provider = create_provider("nono", host)
    case = _loaded()

    result = prove(case, provider)

    assert result.passed is True
    assert [check.id for check in result.known_good] == list(EXPECTED_CHECKS)
    assert all(check.status == "passed" for check in result.known_good)
    failed = [check.id for check in result.known_broken if check.status == "failed"]
    assert failed == [LANGUAGE_CHECK]
