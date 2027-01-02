"""Offline harness helpers for the Phase 2 behavioral case."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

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
    PROBE_RESULT_ENV,
    VerifierPaths,
    application_argv,
    verifier_paths,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-workshop-01-complaints-board-behavioral"
VERIFIER_PROFILE_NAME: str = "verifier.json"
APPLICATION_PROFILE_NAME: str = "application.json"
CASE_ENV_TIMEOUT_SECONDS: int = 300
GRADER_TIMEOUT_SECONDS: int = 300

PHASE2_MODULE: str = "grader_tests/test_phase2_complaints.py"
RETURNS_200_CHECK: str = f"{PHASE2_MODULE}::test_complaints_board_returns_200"
HEADING_CHECK: str = f"{PHASE2_MODULE}::test_complaints_board_has_heading"
BOARD_LAYOUT_CHECK: str = f"{PHASE2_MODULE}::test_complaints_board_keeps_shared_layout"
CARD_COUNT_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_board_shows_one_card_per_complaint"
)
CARD_DETAIL_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_board_cards_show_agent_name_text_and_date"
)
POSITIONAL_CHECK: str = f"{PHASE2_MODULE}::test_complaint_constructs_positionally"
TIMEZONE_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaint_gets_own_timezone_aware_timestamp"
)
SEED_COUNT_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_list_is_module_level_seeded_three_to_five"
)
SCOPE_CHECK: str = (
    f"{PHASE2_MODULE}::test_seeded_complaints_include_scope_creep_never_ends"
)


def _loaded() -> LoadedCase:
    """Load the preliminary behavioral case through the registry."""
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(CASE_ID), REPOSITORY_ROOT)


def _baseline_files(case: LoadedCase, baseline: Path) -> dict[str, str]:
    """Return one baseline's overlay files as text, keyed by relative path."""
    return {
        path.relative_to(baseline).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(baseline.rglob("*"))
        if path.is_file()
    }


def _good(case: LoadedCase) -> dict[str, str]:
    """Return the known-good overlay files as text."""
    return _baseline_files(case, case.known_good)


def _models(files: dict[str, str], models: str) -> dict[str, str]:
    """Replace only the model source in one known-good overlay."""
    return {**files, "models.py": models}


def _build_case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return an interpreter built offline from the case workspace lock."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is absent, so the case environment cannot be built")
    case = _loaded()
    directory = tmp_path_factory.mktemp("phase2-case-environment")
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy2(case.workspace / name, directory / name)
    environment = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(directory / ".venv")}
    # Keep the case build out of the environment that operates this suite.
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
        timeout=CASE_ENV_TIMEOUT_SECONDS,
        check=False,
    )
    python = directory / ".venv" / "bin" / "python"
    if result.returncode != 0:
        pytest.skip(
            "the case environment is not buildable offline: "
            f"{result.stderr.strip()[-400:]}"
        )
    assert python.is_file(), (
        f"The case build wrote no interpreter below {directory}: "
        f"{result.stdout.strip()[-400:]}"
    )
    return python


def _free_port() -> int:
    """Return one currently free loopback port."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = listener.getsockname()
        return int(address[1])


@dataclass(frozen=True)
class _GraderOutcome:
    """The failed check ids and their assertion messages."""

    failures: tuple[str, ...]
    messages: dict[str, str]


def _grader_outcome(
    directory: Path,
    python: Path,
    files: Mapping[str, str],
    *,
    probe_source: str | None = None,
) -> _GraderOutcome:
    """Operate the probe, application, and verifier without Nono."""
    case = _loaded()
    paths = _verifier_tree(directory, files, probe_source=probe_source)
    if paths.probe_script is not None and paths.probe_result is not None:
        paths.probe_result.unlink(missing_ok=True)
        subprocess.run(
            (str(python), "-P", str(paths.probe_script)),
            cwd=paths.application_workspace,
            env={
                "PATH": os.environ.get("PATH", ""),
                "HOME": str(paths.application_tmp),
                "TMPDIR": str(paths.application_tmp),
                PROBE_RESULT_ENV: str(paths.probe_result),
                "NO_COLOR": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            capture_output=True,
            text=True,
            timeout=GRADER_TIMEOUT_SECONDS,
            check=False,
        )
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
    target = str(paths.root / GRADER_DIRECTORY)
    grader_environment = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(paths.root / "tmp"),
        "TMPDIR": str(paths.root / "tmp"),
        VERIFIER_WORKSPACE_ENV: str(paths.workspace),
        APPLICATION_URL_ENV: f"http://127.0.0.1:{port}",
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    if paths.probe_result is not None:
        grader_environment[PROBE_RESULT_ENV] = str(paths.probe_result)
    try:
        result = subprocess.run(
            (*grader_argv(python, config, target), "--tb=short", "-rf"),
            cwd=paths.workspace,
            env=grader_environment,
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
    messages = _failure_messages(result.stdout)
    return _GraderOutcome(failures=tuple(messages), messages=messages)


def _grader_failures(
    directory: Path, python: Path, files: Mapping[str, str]
) -> tuple[str, ...]:
    """Return the check ids that failed for one submission."""
    return _grader_outcome(directory, python, files).failures


def _failure_messages(output: str) -> dict[str, str]:
    """Return the assertion message for each failed grader node id."""
    prefix = "FAILED "
    messages: dict[str, str] = {}
    for line in output.splitlines():
        if not line.startswith(prefix):
            continue
        failed = line.removeprefix(prefix)
        node_id, _, message = failed.partition(" - ")
        relative = node_id.partition("grader_tests/")[2]
        assert relative, node_id
        messages[f"grader_tests/{relative}"] = message
    details: dict[str, str] = {}
    current_test = ""
    for line in output.splitlines():
        if line.startswith("_") and line.endswith("_") and " test_" in line:
            current_test = line.strip("_").strip()
        elif line.startswith("E   ") and current_test:
            details[current_test] = line.removeprefix("E   ")
    for check in messages:
        test_name = check.rpartition("::")[2]
        if test_name in details:
            messages[check] = details[test_name]
    return dict(sorted(messages.items()))


def _verifier_tree(
    directory: Path,
    files: Mapping[str, str],
    *,
    probe_source: str | None = None,
) -> VerifierPaths:
    """Install one submission workspace in the shared verifier tree."""
    case = _loaded()
    source = directory / "submission"
    shutil.copytree(case.workspace, source)
    for relative, content in files.items():
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    root = directory / "verifier"
    probe_path: Path | None = None
    if probe_source is not None:
        probe_path = directory / "application_probe.py"
        probe_path.write_text(probe_source, encoding="utf-8")
    elif case.spec.interface.probe is not None:
        probe_path = case.grader / case.spec.interface.probe
    return verifier_paths(
        root=root,
        grader_source=case.grader,
        workspace_source=source,
        profile=root / VERIFIER_PROFILE_NAME,
        log_directory=root / "logs",
        application_profile=root / APPLICATION_PROFILE_NAME,
        probe_source=probe_path,
        probe_profile=(root / "sandbox-probe.json" if probe_path is not None else None),
    )
