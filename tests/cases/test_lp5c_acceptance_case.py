"""Prove the LP.5c public acceptance check uses the intended models.py identity."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.registry import Registry

if TYPE_CHECKING:
    from collections.abc import Mapping

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-workshop-01-complaints-board-lp5c-acceptance-r2"
CHECK_COMMAND: tuple[str, ...] = (
    "-m",
    "pytest",
    "-q",
    "acceptance/test_phase2_acceptance.py",
)
SHADOW_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


complaints = [
    Complaint("Shadow One", "Shadow text one."),
    Complaint("Shadow Two", "Shadow text two."),
    Complaint("Shadow Bolt", "Scope creep never ends."),
]
"""


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is absent")
    case = load_case(Registry.load(REPOSITORY_ROOT).entry(CASE_ID), REPOSITORY_ROOT)
    directory = tmp_path_factory.mktemp("lp5c-acceptance-env")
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
    if result.returncode != 0:
        pytest.skip(f"case environment unavailable: {result.stderr[-300:]}")
    return directory / ".venv" / "bin" / "python"


def _workspace(directory: Path, baseline: str | None, extra: Mapping[str, str]) -> Path:
    case = load_case(Registry.load(REPOSITORY_ROOT).entry(CASE_ID), REPOSITORY_ROOT)
    workspace = directory / "workspace"
    shutil.copytree(case.workspace, workspace)
    if baseline is not None:
        for source in sorted((case.root / "baseline" / baseline).rglob("*")):
            if source.is_file():
                target = workspace / source.relative_to(
                    case.root / "baseline" / baseline
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    for relative, content in extra.items():
        target = workspace / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return workspace


def _public_check(python: Path, workspace: Path) -> int:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(workspace.parent / "home"),
        "TMPDIR": str(workspace.parent / "tmp"),
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    Path(env["HOME"]).mkdir(exist_ok=True)
    Path(env["TMPDIR"]).mkdir(exist_ok=True)
    result = subprocess.run(
        (str(python), *CHECK_COMMAND),
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return result.returncode


def test_public_check_passes_known_good(case_python: Path, tmp_path: Path) -> None:
    workspace = _workspace(tmp_path / "good", "known-good", {})
    assert _public_check(case_python, workspace) == 0


def test_public_check_fails_known_broken(case_python: Path, tmp_path: Path) -> None:
    workspace = _workspace(tmp_path / "broken", "known-broken", {})
    assert _public_check(case_python, workspace) == 1


def test_public_check_rejects_a_models_package_that_shadows_models_py(
    case_python: Path, tmp_path: Path
) -> None:
    workspace = _workspace(
        tmp_path / "shadow",
        "known-good",
        {"models/__init__.py": SHADOW_MODELS},
    )
    assert _public_check(case_python, workspace) == 1
