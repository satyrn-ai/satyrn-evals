"""Prove the Feature acceptance case matches the frozen Feature edition."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.registry import Registry

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-medium-r2-feature-easy-acceptance"
BASE_CASE_ID: str = "agentclinic-medium-r2-feature-easy"
ACCEPTANCE_FILES: tuple[str, ...] = tuple(
    f"acceptance/feature{index}_acceptance.py" for index in range(1, 5)
)


def _case(case_id: str = CASE_ID) -> LoadedCase:
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(case_id), REPOSITORY_ROOT)


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is absent")
    case = _case()
    directory = tmp_path_factory.mktemp("feature-acceptance-env")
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


def _workspace(directory: Path, baseline: str) -> Path:
    case = _case()
    workspace = directory / "workspace"
    shutil.copytree(case.workspace, workspace)
    for source in sorted((case.root / "baseline" / baseline).rglob("*")):
        if source.is_file():
            target = workspace / source.relative_to(case.root / "baseline" / baseline)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    return workspace


def _public_check(python: Path, workspace: Path, relative: str) -> int:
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
        (str(python), "-m", "pytest", "-q", relative),
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return result.returncode


def test_case_loads_four_ordered_acceptance_steps() -> None:
    case = _case()
    assert [step.file for step in case.acceptance_steps] == list(ACCEPTANCE_FILES)
    for step in case.acceptance_steps:
        assert step.command == (
            "{python}",
            "-m",
            "pytest",
            "-q",
            step.file,
        )
        assert (case.workspace / step.file).is_file()


def test_case_matches_the_frozen_feature_edition_except_acceptance_files() -> None:
    acceptance_case = _case()
    base = _case(BASE_CASE_ID)
    acceptance_files = {
        path.relative_to(acceptance_case.root).as_posix()
        for path in acceptance_case.root.rglob("*")
        if path.is_file()
    }
    base_files = {
        path.relative_to(base.root).as_posix()
        for path in base.root.rglob("*")
        if path.is_file()
    }
    added = {f"workspace/{relative}" for relative in ACCEPTANCE_FILES}
    assert acceptance_files - base_files == added
    assert base_files - acceptance_files == set()
    for relative in sorted(base_files - {"case.yaml"}):
        assert (acceptance_case.root / relative).read_bytes() == (
            base.root / relative
        ).read_bytes(), relative
    for relative in (
        "prompts",
        "grader",
        "baseline",
        "SUITE-LICENSE",
        "provenance.json",
        "workspace/uv.lock",
    ):
        assert (acceptance_case.root / relative).exists()
    assert (
        base.sha256
        == "d2db34d56d090b404887876dc6182856ad356a2348c166333e66293146a6ddd8"
    )
    assert acceptance_case.sha256 != base.sha256


def test_public_acceptance_files_pass_the_known_good_baseline(
    case_python: Path, tmp_path: Path
) -> None:
    workspace = _workspace(tmp_path / "good", "known-good")
    for relative in ACCEPTANCE_FILES:
        assert _public_check(case_python, workspace, relative) == 0, relative


def test_public_acceptance_files_reject_the_known_broken_heading(
    case_python: Path, tmp_path: Path
) -> None:
    workspace = _workspace(tmp_path / "broken", "known-broken")
    assert _public_check(case_python, workspace, ACCEPTANCE_FILES[0]) == 0
    assert _public_check(case_python, workspace, ACCEPTANCE_FILES[1]) == 1
    assert _public_check(case_python, workspace, ACCEPTANCE_FILES[2]) == 0
    assert _public_check(case_python, workspace, ACCEPTANCE_FILES[3]) == 0
