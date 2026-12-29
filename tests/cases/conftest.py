"""Shared fixtures for the case loader and the runtime case consumers."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import ManifestEntry, Publication, content_hash
from satyrn_evals.cases.registry import Registry
from tests.cases.agentclinic_helpers import CASE_ENV_TIMEOUT_SECONDS, loaded

CASE_ID: str = "alpha"
INSTRUCTION: str = "Build the alpha home page.\n\nKeep the navigation links.\n"
KNOWN_BROKEN_CHECK: str = "grader_tests/test_home.py::test_home_has_html5_doctype"
EXPECTED_CHECKS: tuple[str, ...] = (KNOWN_BROKEN_CHECK,)
LAYOUT_ALLOW: tuple[str, ...] = ("app.py", "templates/**", "specs/**")
LAYOUT_IGNORE: tuple[str, ...] = (".venv/**", "__pycache__/**")
PROVENANCE_SOURCE: str = "https://example.test/suite"
PROVENANCE_COMMIT: str = "0123456789abcdef"
PROVENANCE_LICENSE: dict[str, object] = {
    "status": "licensed",
    "identifier": "MIT",
    "text": "SUITE-LICENSE",
}
PROVENANCE_AUTHOR: str = "case-author"
PROVENANCE_REVIEWER: str = "case-reviewer"
REDACTION_PATTERNS: tuple[str, ...] = ("credential", "home-path")
REDACTION_APPLIED_AT: str = "2026-12-14T23:00:00Z"

GRADER_TESTS: str = """\
def test_home_has_html5_doctype() -> None:
    pass
"""

CASE_YAML: str = """\
id: {case_id}
title: The alpha case
inputs:
  instruction: instruction.md
  workspace: workspace
interface:
  command:
    - "{{python}}"
    - "-P"
    - "-m"
    - "uvicorn"
    - "app:app"
    - "--app-dir"
    - "."
    - "--host"
    - "127.0.0.1"
    - "--port"
    - "{{port}}"
sandbox:
  hardware: local-gpu
  network: loopback-only
  artifacts: [workspace]
  toolchains: [pi, python, llama.cpp]
expected_output:
  checks:
    - grader_tests/test_home.py::test_home_has_html5_doctype
  known_broken_check: grader_tests/test_home.py::test_home_has_html5_doctype
metadata:
  tags: [web]
  source: {source}
"""


@dataclass(frozen=True)
class TemporaryCase:
    """One authored case below a temporary repository root."""

    root: Path
    entry: ManifestEntry
    case_dir: Path


def write_case(
    root: Path,
    *,
    case_id: str = CASE_ID,
    provenance_name: str = "provenance.json",
    license_data: dict[str, object] | None = None,
    publication: Publication = "published",
) -> TemporaryCase:
    """Write a complete case directory and its manifest entry below a root."""
    case_dir = root / "cases" / case_id
    workspace = case_dir / "workspace"
    (workspace / "specs").mkdir(parents=True)
    (workspace / "specs" / "mission.md").write_text("The alpha mission.\n")
    (case_dir / "grader").mkdir()
    (case_dir / "grader" / "layout.json").write_text(
        json.dumps({"allow": list(LAYOUT_ALLOW), "ignore": list(LAYOUT_IGNORE)}) + "\n"
    )
    (case_dir / "grader" / "test_home.py").write_text(GRADER_TESTS)
    for baseline in ("known-good", "known-broken"):
        (case_dir / "baseline" / baseline).mkdir(parents=True)
    (case_dir / "instruction.md").write_text(INSTRUCTION)
    (case_dir / "SUITE-LICENSE").write_text("MIT License\n")
    (case_dir / provenance_name).write_text(
        json.dumps(
            {
                "source": PROVENANCE_SOURCE,
                "commit": PROVENANCE_COMMIT,
                "license": (
                    PROVENANCE_LICENSE if license_data is None else license_data
                ),
                "author": PROVENANCE_AUTHOR,
                "reviewer": PROVENANCE_REVIEWER,
                "redaction": {
                    "patterns": list(REDACTION_PATTERNS),
                    "applied_at": REDACTION_APPLIED_AT,
                },
            }
        )
        + "\n"
    )
    (case_dir / "case.yaml").write_text(
        CASE_YAML.format(case_id=case_id, source=provenance_name)
    )
    entry = ManifestEntry(
        id=case_id,
        sha256=content_hash(case_dir),
        approved_by="review",
        publication=publication,
    )
    (root / "cases" / "manifest.json").write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": entry.id,
                        "sha256": entry.sha256,
                        "approved_by": entry.approved_by,
                        "publication": entry.publication,
                    }
                ]
            }
        )
        + "\n"
    )
    return TemporaryCase(root=root, entry=entry, case_dir=case_dir)


@pytest.fixture
def temporary_case(tmp_path: Path) -> TemporaryCase:
    """Write one complete case below a temporary repository root."""
    return write_case(tmp_path / "repo")


@pytest.fixture
def loaded_case(temporary_case: TemporaryCase) -> LoadedCase:
    """Load the approved temporary case through the registry."""
    registry = Registry.load(temporary_case.root)
    entry = registry.entry(temporary_case.entry.id)
    return load_case(entry, temporary_case.root)


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return an interpreter built offline from the case workspace lock."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is absent, so the case environment cannot be built")
    case = loaded()
    directory = tmp_path_factory.mktemp("case-environment")
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy2(case.workspace / name, directory / name)
    environment = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(directory / ".venv")}
    # The devenv shell names its own virtual environment in
    # UV_PROJECT_ENVIRONMENT. Without this override, uv would sync the case
    # dependencies into the environment that runs the suite, and it would
    # remove this harness from it. `runtime/sandbox.py` isolates the agent
    # build the same way.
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
