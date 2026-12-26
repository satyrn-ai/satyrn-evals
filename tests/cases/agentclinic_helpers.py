"""The real AgentClinic case data that its case and grader tests share."""

from __future__ import annotations

from pathlib import Path

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import Provenance, Redaction
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.grade import Layout

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-01-home-page"
APPROVER: str = "rochecompaan"
EXPECTED_CHECKS: tuple[str, ...] = (
    "grader_tests/test_phase1_home.py::test_app_module_exposes_the_fastapi_application",
    "grader_tests/test_phase1_home.py::test_app_runs_uvicorn_with_reload_only_under_a_main_guard",
    "grader_tests/test_phase1_home.py::test_home_declares_a_responsive_viewport",
    "grader_tests/test_phase1_home.py::test_home_declares_the_python_favicon",
    "grader_tests/test_phase1_home.py::test_home_has_html5_doctype",
    "grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language",
    "grader_tests/test_phase1_home.py::test_home_loads_bootstrap_css_in_the_head",
    "grader_tests/test_phase1_home.py::test_home_loads_the_bootstrap_bundle_after_the_page_content",
    "grader_tests/test_phase1_home.py::test_home_renders_a_hero_with_tagline_and_welcome_paragraph",
    "grader_tests/test_phase1_home.py::test_home_renders_a_navbar_with_brand_and_links",
    "grader_tests/test_phase1_home.py::test_home_renders_the_shared_layout",
    "grader_tests/test_phase1_home.py::test_home_still_has_navigation_links",
    "grader_tests/test_phase1_home.py::test_home_still_returns_200_and_tagline",
    "grader_tests/test_phase1_home.py::test_home_titles_the_page_agentclinic",
)
LANGUAGE_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language"
)
LAYOUT_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_renders_the_shared_layout"
)
TAGLINE_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_still_returns_200_and_tagline"
)
HERO_CHECK: str = (
    "grader_tests/test_phase1_home.py"
    "::test_home_renders_a_hero_with_tagline_and_welcome_paragraph"
)
BOOTSTRAP_BUNDLE_CHECK: str = (
    "grader_tests/test_phase1_home.py"
    "::test_home_loads_the_bootstrap_bundle_after_the_page_content"
)
BOOTSTRAP_CSS_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_loads_bootstrap_css_in_the_head"
)
TITLE_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_titles_the_page_agentclinic"
)
UVICORN_CHECK: str = (
    "grader_tests/test_phase1_home.py"
    "::test_app_runs_uvicorn_with_reload_only_under_a_main_guard"
)
VERIFIER_PROFILE_NAME: str = "verifier.json"
APPLICATION_PROFILE_NAME: str = "application.json"
"""The throwaway profile file name that the offline tree names."""
GRADER_MODULE: str = "grader_tests/test_phase1_home.py"
"""The one grader module that every expected check names."""

CASE_ENV_TIMEOUT_SECONDS: int = 300
"""The time limit to build the case environment from the pinned lock."""

GRADER_TIMEOUT_SECONDS: int = 300
"""The time limit for one offline grader run."""
LAYOUT: Layout = Layout(
    allow=("app.py", "models.py", "templates/**", "tests/**", "specs/**"),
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


def loaded() -> LoadedCase:
    """Load the approved real case through the registry."""
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(CASE_ID), REPOSITORY_ROOT)


def expected_instruction(case: LoadedCase) -> str:
    """Join the three specs and the prompt in the authored order."""
    specs = case.workspace / "specs"
    parts: list[str] = [(specs / name).read_text().strip() for name in SPEC_PARTS]
    parts.append(PROMPT)
    return "\n\n".join(parts)


def workspace_text(workspace: Path) -> str:
    """Return every workspace file as one text value."""
    return "\n".join(
        path.read_text(errors="replace")
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    )


def tree_contents(directory: Path) -> dict[str, bytes]:
    """Return every regular file below one tree, keyed by its relative path."""
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def known_good_text(case: LoadedCase) -> dict[str, str]:
    """Return the real known-good files decoded as text."""
    return {
        name: content.decode()
        for name, content in tree_contents(case.known_good).items()
    }
