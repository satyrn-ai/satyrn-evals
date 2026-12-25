"""Prove the real AgentClinic case with the real provider on a qualified host."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from satyrn_evals.cases.fixture import prove
from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.model_profile import load_model_profile
from satyrn_evals.sandbox.provider import create_provider

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-01-home-page"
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
HOST_PROFILE: str | None = os.environ.get("SATYRN_HOST_PROFILE") or None
MODEL_PROFILE: str | None = os.environ.get("SATYRN_MODEL_PROFILE") or None


def _loaded() -> LoadedCase:
    """Load the approved real case through the registry."""
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(CASE_ID), REPOSITORY_ROOT)


@pytest.mark.skipif(
    HOST_PROFILE is None or MODEL_PROFILE is None,
    reason=(
        "SATYRN_HOST_PROFILE or SATYRN_MODEL_PROFILE is absent, so the sandbox "
        "proof cannot start"
    ),
)
def test_the_agentclinic_case_proves_in_the_sandbox() -> None:
    """Prove both baselines with the real provider on a qualified host."""
    profile_path = os.environ.get("SATYRN_HOST_PROFILE")
    assert profile_path is not None
    model_profile_path = os.environ.get("SATYRN_MODEL_PROFILE")
    assert model_profile_path is not None
    load_model_profile(Path(model_profile_path))
    host = load_host_profile(Path(profile_path))
    provider = create_provider("nono", host)
    case = _loaded()
    result = prove(case, provider)
    assert result.passed is True
    assert [check.id for check in result.known_good] == list(EXPECTED_CHECKS)
    assert all(check.status == "passed" for check in result.known_good)
    failed = [check.id for check in result.known_broken if check.status == "failed"]
    assert failed == [LANGUAGE_CHECK]
