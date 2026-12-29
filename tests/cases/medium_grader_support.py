"""Shared helpers for the Medium r2 grader proof and contract matrix."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.grade import (
    VERIFIER_WORKSPACE_ENV,
    grader_argv,
    write_pytest_config,
)
from satyrn_evals.runtime.verifier import (
    APPLICATION_URL_ENV,
    GRADER_DIRECTORY,
    VerifierPaths,
    application_argv,
    verifier_paths,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    import pytest

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-medium-r2"
VERIFIER_PROFILE_NAME: str = "verifier.json"
APPLICATION_PROFILE_NAME: str = "application.json"

PHASE1_MODULE: str = "grader_tests/test_phase1_home.py"
PHASE2_MODULE: str = "grader_tests/test_phase2_board.py"
PHASE3_MODULE: str = "grader_tests/test_phase3_add.py"
PHASE4_MODULE: str = "grader_tests/test_phase4_resolve_reopen.py"

RETURNS_200_CHECK: str = f"{PHASE1_MODULE}::test_home_still_returns_200_and_tagline"
DOCTYPE_CHECK: str = f"{PHASE1_MODULE}::test_home_has_html5_doctype"
LANGUAGE_CHECK: str = (
    f"{PHASE1_MODULE}::test_home_html_element_declares_english_language"
)
NAV_CHECK: str = f"{PHASE1_MODULE}::test_home_still_has_navigation_links"

HEADING_CHECK: str = f"{PHASE2_MODULE}::test_complaints_board_still_has_its_heading"
SEED_COMPLAINT_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_board_still_lists_seed_complaint"
)
SEED_DETAIL_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_board_still_renders_seed_complaint_details"
)
BOARD_LAYOUT_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_board_preserves_the_shared_layout"
)
MODEL_CONTRACT_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaint_model_contract_is_preserved"
)
SEED_COUNT_CHECK: str = f"{PHASE2_MODULE}::test_seed_complaint_count_is_preserved"

FORM_CHECK: str = f"{PHASE3_MODULE}::test_complaints_board_renders_add_complaint_form"
REDIRECT_CHECK: str = (
    f"{PHASE3_MODULE}::test_post_complaint_redirects_to_complaints_board"
)
POSTED_CHECK: str = (
    f"{PHASE3_MODULE}::test_posted_complaint_appears_on_complaints_board"
)

IDENTITY_CHECK: str = (
    f"{PHASE4_MODULE}::test_complaint_identity_is_stable_and_keyword_only"
)
SEED_IDS_CHECK: str = f"{PHASE4_MODULE}::test_seed_complaints_have_distinct_ids"
RESOLVE_CHECK: str = (
    f"{PHASE4_MODULE}::test_resolve_route_marks_complaint_resolved_and_redirects"
)
REOPEN_CHECK: str = (
    f"{PHASE4_MODULE}::test_reopen_route_marks_complaint_open_and_redirects"
)
ORDER_CHECK: str = f"{PHASE4_MODULE}::test_resolve_reopen_does_not_reorder_the_board"


def loaded_case() -> LoadedCase:
    """Return the approved Medium r2 case through the registry."""
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(CASE_ID), REPOSITORY_ROOT)


def build_case_python(
    tmp_path_factory: pytest.TempPathFactory,
) -> Path:
    """Build one offline case environment from the pinned workspace lock."""
    uv = shutil.which("uv")
    if uv is None:
        msg = "uv is absent, so the case environment cannot be built"
        raise RuntimeError(msg)
    case = loaded_case()
    directory = tmp_path_factory.mktemp("medium-case-environment")
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy2(case.workspace / name, directory / name)
    environment = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(directory / ".venv")}
    result = subprocess.run(
        (
            uv,
            "sync",
            "--frozen",
            "--offline",
            "--no-install-project",
            "--project",
            str(directory),
        ),
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    python = directory / ".venv" / "bin" / "python"
    if result.returncode != 0:
        msg = f"the case environment is not buildable offline: {result.stderr[-400:]}"
        raise RuntimeError(msg)
    assert python.is_file(), f"The case build wrote no interpreter: {python}"
    return python


def free_port() -> int:
    """Return one currently free loopback port."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def verifier_tree(directory: Path, files: Mapping[str, str]) -> VerifierPaths:
    """Install one submission workspace in a verifier tree."""
    case = loaded_case()
    source = directory / "submission"
    shutil.copytree(case.workspace, source)
    for relative, content in files.items():
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    root = directory / "verifier"
    return verifier_paths(
        root=root,
        grader_source=case.grader,
        workspace_source=source,
        profile=root / VERIFIER_PROFILE_NAME,
        log_directory=root / "logs",
        application_profile=root / APPLICATION_PROFILE_NAME,
    )


def failed_ids(output: str) -> tuple[str, ...]:
    """Return the grader node ids that one pytest report marks as failed."""
    failed: list[str] = []
    for line in output.splitlines():
        if not line.startswith("FAILED "):
            continue
        node_id = line.removeprefix("FAILED ").split(" - ")[0].strip()
        relative = node_id.partition("grader_tests/")[2]
        assert relative, node_id
        failed.append(f"grader_tests/{relative}")
    return tuple(sorted(failed))


def grader_failures(
    directory: Path,
    python: Path,
    files: Mapping[str, str],
    *,
    check: str | None = None,
) -> tuple[str, ...]:
    """Return the failed checks for one submission in a verifier tree."""
    case = loaded_case()
    paths = verifier_tree(directory, files)
    port = free_port()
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
    if check is None:
        target = str(paths.root / GRADER_DIRECTORY)
    else:
        relative, _, test_id = check.partition("::")
        relative = relative.removeprefix(f"{GRADER_DIRECTORY}/")
        target = f"{paths.root / GRADER_DIRECTORY / relative}::{test_id}"
    try:
        result = subprocess.run(
            (*grader_argv(python, config, target), "--tb=no", "-rf"),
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
            timeout=300,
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
    return failed_ids(result.stdout)


def baseline_files(case: LoadedCase, baseline: Path) -> dict[str, str]:
    """Return one baseline's overlay files as text, keyed by relative path."""
    return {
        path.relative_to(baseline).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(baseline.rglob("*"))
        if path.is_file()
    }


def good_files(case: LoadedCase) -> dict[str, str]:
    """Return the known-good baseline files."""
    return baseline_files(case, case.known_good)


def models_files(files: dict[str, str], models: str) -> dict[str, str]:
    """Return one submission with its `models.py` replaced."""
    return {**files, "models.py": models}
