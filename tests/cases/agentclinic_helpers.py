"""The real AgentClinic case data that its case and grader tests share."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import License, Provenance, Redaction
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.grade import (
    VERIFIER_WORKSPACE_ENV,
    Layout,
    grader_argv,
    write_pytest_config,
)
from satyrn_evals.runtime.verifier import (
    APPLICATION_URL_ENV,
    VerifierPaths,
    application_argv,
    grader_target,
    verifier_paths,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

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
    license=License(status="licensed", identifier="MIT", text="SUITE-LICENSE"),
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


def _free_port() -> int:
    """Return one currently free loopback port."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = listener.getsockname()
        return int(address[1])


def _grader_failures(
    directory: Path, python: Path, files: Mapping[str, str]
) -> tuple[str, ...]:
    """Return the checks that failed for one submission in a verifier tree."""
    case = loaded()
    paths = _verifier_tree(directory, files)
    port = _free_port()
    application = subprocess.Popen(
        application_argv(case.spec.interface.command, python, port),
        cwd=paths.application_workspace,
        env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(paths.application_tmp),
            "TMPDIR": str(paths.application_tmp),
            "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    config = write_pytest_config(paths.root)
    try:
        result = subprocess.run(
            (
                *grader_argv(python, config, grader_target(paths.root, GRADER_MODULE)),
                "--tb=no",
                "-rf",
            ),
            cwd=paths.workspace,
            env={
                "PATH": os.environ.get("PATH", ""),
                "HOME": str(paths.root / "tmp"),
                "TMPDIR": str(paths.root / "tmp"),
                VERIFIER_WORKSPACE_ENV: str(paths.workspace),
                APPLICATION_URL_ENV: f"http://127.0.0.1:{port}",
                "NO_COLOR": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            capture_output=True,
            text=True,
            timeout=GRADER_TIMEOUT_SECONDS,
            check=False,
        )
    finally:
        application.terminate()
        try:
            application.wait(timeout=5)
        except subprocess.TimeoutExpired:
            application.kill()
            application.wait()
    assert result.returncode in (0, 1), result.stdout + result.stderr
    return _failed_ids(result.stdout)


def _failed_ids(output: str) -> tuple[str, ...]:
    """Return the node ids that one grader report marks as failed."""
    prefix = "FAILED "
    failed: list[str] = []
    for line in output.splitlines():
        if not line.startswith(prefix):
            continue
        node_id = line.removeprefix(prefix).split(" - ")[0].strip()
        _, _, test_id = node_id.partition("::")
        failed.append(f"{GRADER_MODULE}::{test_id}")
    return tuple(sorted(failed))


def _verifier_tree(directory: Path, files: Mapping[str, str]) -> VerifierPaths:
    """Return the verifier tree that the proof and a trial must share."""
    case = loaded()
    source = directory / "submission"
    shutil.copytree(case.workspace, source)
    for relative, content in files.items():
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return _verifier_tree_from(directory, source)


def _verifier_tree_from(directory: Path, source: Path) -> VerifierPaths:
    """Install one submission workspace in a verifier tree."""
    root = directory / "verifier"
    return verifier_paths(
        root=root,
        grader_source=loaded().grader,
        workspace_source=source,
        profile=root / VERIFIER_PROFILE_NAME,
        log_directory=root / "logs",
        application_profile=root / APPLICATION_PROFILE_NAME,
    )
