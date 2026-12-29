"""Prove the Medium r2 fixture baselines with the isolated grader."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from satyrn_evals.cases.loader import LoadedCase
from tests.cases.medium_grader_support import (
    HEADING_CHECK,
    baseline_files,
    build_case_python,
    good_files,
    grader_failures,
    loaded_case,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return an interpreter built offline from the case workspace lock."""
    return build_case_python(tmp_path_factory)


def test_medium_grader_passes_known_good(case_python: Path, tmp_path: Path) -> None:
    """The known-good baseline passes every approved check."""
    assert grader_failures(tmp_path, case_python, good_files(loaded_case())) == ()


def test_medium_grader_fails_known_broken_heading(
    case_python: Path, tmp_path: Path
) -> None:
    """The known-broken baseline fails only the named heading check."""
    case: LoadedCase = loaded_case()
    failures = grader_failures(
        tmp_path, case_python, baseline_files(case, case.known_broken)
    )
    assert failures == (HEADING_CHECK,)
