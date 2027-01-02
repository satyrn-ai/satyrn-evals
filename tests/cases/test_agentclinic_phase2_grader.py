"""Reproduce the static Phase 2 model and seed grading errors."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.cases.agentclinic_phase2_fixtures import (
    BASE_MODEL_MODELS,
    EXTRA_REQUIRED_ARGUMENT_MODELS,
    FIXED_TIMESTAMP_MODELS,
    KEYWORD_SEEDS_MODELS,
    KW_ONLY_MODELS,
    MISSING_SCOPE_MODELS,
    MODULE_QUALIFIED_MODELS,
    NAIVE_POST_INIT_MODELS,
    PERMITTED_PYDANTIC_MODELS,
    PLAIN_CLASS_MODELS,
    POST_INIT_TIMEZONE_MODELS,
    SHARED_TIMESTAMP_MODELS,
    SPELLING_ONLY_TIMEZONE_MODELS,
    TWO_SEEDS_MODELS,
)
from tests.cases.agentclinic_phase2_helpers import (
    POSITIONAL_CHECK,
    SCOPE_CHECK,
    SEED_COUNT_CHECK,
    TIMEZONE_CHECK,
    _baseline_files,
    _build_case_python,
    _good,
    _grader_failures,
    _loaded,
    _models,
)


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the case interpreter without changing the suite environment."""
    return _build_case_python(tmp_path_factory)


def test_phase2_grader_accepts_the_known_good_baseline(
    case_python: Path, tmp_path: Path
) -> None:
    """The imported static grader passes the original known-good files."""
    failures = _grader_failures(tmp_path, case_python, _good(_loaded()))
    assert failures == ()


def test_phase2_grader_fails_only_the_timezone_check_on_known_broken(
    case_python: Path, tmp_path: Path
) -> None:
    """The original known-broken baseline has one naive timestamp error."""
    case = _loaded()
    files = _baseline_files(case, case.known_broken)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (TIMEZONE_CHECK,)


def test_phase2_grader_accepts_d52c72_post_init_timezone(
    case_python: Path, tmp_path: Path
) -> None:
    """The valid d52c72 post-init timestamp must not fail the timezone check."""
    d52c72_files = _models(_good(_loaded()), POST_INIT_TIMEZONE_MODELS)
    assert _grader_failures(tmp_path, case_python, d52c72_files) == ()


def test_phase2_grader_accepts_keyword_seeds_and_list_appends(
    case_python: Path, tmp_path: Path
) -> None:
    """Keyword seeds and a list append create valid module-level seeds."""
    files = _models(_good(_loaded()), KEYWORD_SEEDS_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_accepts_module_qualified_dataclasses(
    case_python: Path, tmp_path: Path
) -> None:
    """Module-qualified dataclass and field names satisfy the model contract."""
    files = _models(_good(_loaded()), MODULE_QUALIFIED_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_accepts_a_plain_class(case_python: Path, tmp_path: Path) -> None:
    """A plain class can supply positional construction and aware timestamps."""
    files = _models(_good(_loaded()), PLAIN_CLASS_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_accepts_a_permitted_pydantic_model(
    case_python: Path, tmp_path: Path
) -> None:
    """A Pydantic model can meet the positional and timestamp contract."""
    files = _models(_good(_loaded()), PERMITTED_PYDANTIC_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_rejects_kw_only_dataclass_construction(
    case_python: Path, tmp_path: Path
) -> None:
    """A keyword-only constructor fails the required positional check."""
    kw_only_files = _models(_good(_loaded()), KW_ONLY_MODELS)
    failures = _grader_failures(tmp_path, case_python, kw_only_files)
    assert POSITIONAL_CHECK in failures
    assert set(failures) <= {POSITIONAL_CHECK, TIMEZONE_CHECK}


def test_phase2_grader_rejects_an_extra_required_argument(
    case_python: Path, tmp_path: Path
) -> None:
    """A third required argument breaks two-value positional construction."""
    files = _models(_good(_loaded()), EXTRA_REQUIRED_ARGUMENT_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert POSITIONAL_CHECK in failures
    assert set(failures) <= {POSITIONAL_CHECK, TIMEZONE_CHECK}


def test_phase2_grader_rejects_a_fixed_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    """One fixed timestamp shared by all seeds fails the timestamp check."""
    files = _models(_good(_loaded()), FIXED_TIMESTAMP_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_a_shared_timestamp_factory(
    case_python: Path, tmp_path: Path
) -> None:
    """A factory that returns one shared timestamp fails the timestamp check."""
    files = _models(_good(_loaded()), SHARED_TIMESTAMP_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_a_naive_post_init_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    """A post-init timestamp without a UTC offset fails the timezone check."""
    files = _models(_good(_loaded()), NAIVE_POST_INIT_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_source_text_that_only_names_timezone(
    case_python: Path, tmp_path: Path
) -> None:
    """A timezone name elsewhere in the module cannot make a naive value aware."""
    files = _models(_good(_loaded()), SPELLING_ONLY_TIMEZONE_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_the_invalid_pydantic_model(
    case_python: Path, tmp_path: Path
) -> None:
    """The A0 BaseModel fails positional construction and timestamp freshness."""
    files = _models(_good(_loaded()), BASE_MODEL_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == tuple(sorted((POSITIONAL_CHECK, TIMEZONE_CHECK)))


def test_phase2_grader_rejects_fewer_than_three_seeds(
    case_python: Path, tmp_path: Path
) -> None:
    """Two readable seeds fail only the seed-list size check."""
    files = _models(_good(_loaded()), TWO_SEEDS_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (SEED_COUNT_CHECK,)


def test_phase2_grader_rejects_a_missing_exact_seed_text(
    case_python: Path, tmp_path: Path
) -> None:
    """Three readable seeds still require the exact scope-creep text."""
    files = _models(_good(_loaded()), MISSING_SCOPE_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (SCOPE_CHECK,)
